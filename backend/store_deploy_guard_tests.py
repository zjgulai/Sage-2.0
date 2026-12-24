"""Stage-2 regression guards for .sagepack key fixtures, pin enforcement and deploy entrypoint."""

from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import tempfile
from unittest import mock

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from django.test import TestCase, override_settings

from .store_v2_wave2_bundles import (
    build_artifact_delivery_descriptor,
    build_wave2_knowledge_bundle_payload,
    reset_ephemeral_test_signing_key,
    verify_sagepack_bundle,
)


class StoreWave2SagepackKeyFixtureTests(TestCase):
    def test_dev_test_signing_key_is_deterministic_across_reset(self):
        reset_ephemeral_test_signing_key()
        first = build_wave2_knowledge_bundle_payload('platform-general-compliance-pack', '1.0.0')
        first_desc = build_artifact_delivery_descriptor(
            'platform-general-compliance-pack', 'knowledge_base', '1.0.0')
        reset_ephemeral_test_signing_key()
        second = build_wave2_knowledge_bundle_payload('platform-general-compliance-pack', '1.0.0')
        second_desc = build_artifact_delivery_descriptor(
            'platform-general-compliance-pack', 'knowledge_base', '1.0.0')
        self.assertEqual(first, second)
        self.assertEqual(
            first['sagepackBundle']['manifest']['signature']['signature_hex'],
            second['sagepackBundle']['manifest']['signature']['signature_hex'])
        self.assertEqual(first_desc['artifact_sha256'], second_desc['artifact_sha256'])
        verified = verify_sagepack_bundle(first['sagepackBundle'])
        self.assertTrue(verified['ok'], verified)

    def test_verify_sagepack_bundle_resolves_key_from_ring_and_rejects_unknown_kid(self):
        reset_ephemeral_test_signing_key()
        bundle = build_wave2_knowledge_bundle_payload(
            'platform-general-compliance-pack', '1.0.0')['sagepackBundle']
        self.assertTrue(verify_sagepack_bundle(bundle)['ok'])
        self.assertEqual(
            verify_sagepack_bundle(bundle)['keyId'],
            bundle['manifest']['signature']['key_id'])
        unknown_kid = copy.deepcopy(bundle)
        unknown_kid['manifest']['signature']['key_id'] = 'unknown-kid-x9'
        self.assertEqual(
            verify_sagepack_bundle(unknown_kid)['code'],
            'sagepack-public-key-unknown-kid',
        )
        tampered = copy.deepcopy(bundle)
        tampered['manifest']['signature']['signature_hex'] = ('a' if not
            tampered['manifest']['signature']['signature_hex'].startswith('a') else 'b') \
            + tampered['manifest']['signature']['signature_hex'][1:]
        self.assertEqual(
            verify_sagepack_bundle(tampered)['code'],
            'sagepack-signature-invalid',
        )
        for trust_field, value in (
            ('pinnedPublicKeyPem', '-----BEGIN PUBLIC KEY-----\nabc\n-----END PUBLIC KEY-----\n'),
            ('publicKeyPem', '-----BEGIN PUBLIC KEY-----\nabc\n-----END PUBLIC KEY-----\n'),
            ('trustSelfSigned', True),
        ):
            with self.subTest(trust_field=trust_field):
                infected = copy.deepcopy(bundle)
                infected[trust_field] = value
                self.assertEqual(
                    verify_sagepack_bundle(infected)['code'],
                    'sagepack-trust-field-forbidden',
                )

    def test_production_missing_sagepack_signing_key_fails_closed(self):
        env = {key: value for key, value in os.environ.items()
               if key not in ('SAGE_STORE_SAGEPACK_PRIVATE_KEY_PEM',
                              'SAGE_STORE_SAGEPACK_PRIVATE_KEY_FILE')}
        with mock.patch.dict(os.environ, env, clear=True), override_settings(ENVIRONMENT='production'):
            with self.assertRaisesRegex(RuntimeError, '^SAGEPACK_SIGNING_KEY_UNCONFIGURED$'):
                build_wave2_knowledge_bundle_payload('platform-general-compliance-pack', '1.0.0')


class StoreDeployEntrypointGuardTests(TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        path = (Path(__file__).resolve().parents[1] / 'drafts' / 'restricted-deploy'
                / 'docker-entrypoint.py')
        spec = importlib.util.spec_from_file_location('sage_docker_entrypoint_for_tests', path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        cls.entrypoint = module

    def _write_key(self, directory, name='sagepack_private_key.pem', *, mode=0o400, key=None):
        path = Path(directory) / name
        key = key or Ed25519PrivateKey.generate()
        path.write_bytes(key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        ))
        path.chmod(mode)
        return path

    def _write_core_secrets(self, directory):
        root = Path(directory)
        for name, value in (('django_key', 'synthetic-django-key-' + 'x' * 50),
                            ('db_password', 'synthetic-db-password-' + 'y' * 40)):
            path = root / name
            path.write_text(value, encoding='utf-8')
            path.chmod(0o400)
        return root

    def test_auth_keys_allow_sagepack_key_file_path_only(self):
        self.assertIn('SAGE_STORE_SAGEPACK_PRIVATE_KEY_FILE', self.entrypoint.auth_keys)
        self.assertNotIn('SAGE_STORE_SAGEPACK_PRIVATE_KEY_PEM', self.entrypoint.auth_keys)

    def test_sagepack_key_file_validation_checks_owner_mode_and_ed25519_type(self):
        with tempfile.TemporaryDirectory() as directory:
            good = self._write_key(directory)
            self.entrypoint._validate_sagepack_private_key_file(str(good))
            for mode in (0o444, 0o440, 0o600, 0):
                bad = self._write_key(directory, name=f'key-{mode:o}.pem', mode=mode)
                with self.subTest(mode=oct(mode)):
                    with self.assertRaises(ValueError):
                        self.entrypoint._validate_sagepack_private_key_file(str(bad))
            rsa_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
            rsa_path = self._write_key(directory, name='rsa.pem', key=rsa_key)
            with self.assertRaises(ValueError):
                self.entrypoint._validate_sagepack_private_key_file(str(rsa_path))
            garbage = Path(directory) / 'garbage.pem'
            garbage.write_bytes(b'not a private key')
            garbage.chmod(0o400)
            with self.assertRaises(ValueError):
                self.entrypoint._validate_sagepack_private_key_file(str(garbage))
            with self.assertRaises(OSError):
                self.entrypoint._validate_sagepack_private_key_file(
                    str(Path(directory) / 'missing.pem'))

    def test_production_validation_fails_fast_and_migrate_stays_runnable(self):
        with tempfile.TemporaryDirectory() as directory:
            missing = str(Path(directory) / 'missing.pem')
            with mock.patch.dict(os.environ, {
                    'SAGE_ENV': 'production',
                    'SAGE_STORE_SAGEPACK_PRIVATE_KEY_FILE': missing}, clear=False):
                with self.assertRaises(SystemExit) as caught:
                    self.entrypoint._validate_production_sagepack_key(['gunicorn'])
                self.assertEqual(str(caught.exception), self.entrypoint.SAGEPACK_KEY_FIXED_ERROR)
                self.entrypoint._validate_production_sagepack_key(
                    ['python', 'manage.py', 'migrate', '--noinput'])
            with mock.patch.dict(os.environ, {
                    'SAGE_ENV': 'test',
                    'SAGE_STORE_SAGEPACK_PRIVATE_KEY_FILE': missing}, clear=False):
                self.entrypoint._validate_production_sagepack_key(['gunicorn'])
            good = self._write_key(directory)
            with mock.patch.dict(os.environ, {
                    'SAGE_ENV': 'production',
                    'SAGE_STORE_SAGEPACK_PRIVATE_KEY_FILE': str(good)}, clear=False):
                self.entrypoint._validate_production_sagepack_key(['gunicorn'])

    def test_entrypoint_loads_sagepack_path_from_auth_credentials_and_rejects_bad_key(self):
        with tempfile.TemporaryDirectory() as directory:
            root = self._write_core_secrets(directory)
            key_path = self._write_key(directory)
            credentials = root / 'auth_credentials.json'
            credentials.write_text(json.dumps({
                'SAGE_STORE_SAGEPACK_PRIVATE_KEY_FILE': str(key_path),
            }), encoding='utf-8')
            credentials.chmod(0o400)
            with mock.patch.dict(os.environ, {'SAGE_ENV': 'test'}, clear=False), \
                    mock.patch('os.execvp') as execvp:
                self.entrypoint.main(['python', '-c', 'print("ok")'], secrets_dir=root)
                execvp.assert_called_once_with('python', ['python', '-c', 'print("ok")'])
                self.assertEqual(
                    os.environ['SAGE_STORE_SAGEPACK_PRIVATE_KEY_FILE'], str(key_path))

        with tempfile.TemporaryDirectory() as directory:
            bad_root = self._write_core_secrets(directory)
            bad_key = self._write_key(directory, name='bad.pem', mode=0o444)
            with mock.patch.dict(os.environ, {
                    'SAGE_ENV': 'production',
                    'SAGE_STORE_SAGEPACK_PRIVATE_KEY_FILE': str(bad_key)}, clear=False), \
                    mock.patch('os.execvp') as execvp:
                with self.assertRaises(SystemExit) as caught:
                    self.entrypoint.main(['gunicorn'], secrets_dir=bad_root)
                self.assertEqual(str(caught.exception), self.entrypoint.SAGEPACK_KEY_FIXED_ERROR)
                execvp.assert_not_called()
