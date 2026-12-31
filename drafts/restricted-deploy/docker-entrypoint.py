"""Load only explicitly mounted secrets; supplier credentials belong to app alone."""
import json
import os
import stat
import sys
from pathlib import Path

SECRETS_DIR = Path('/run/secrets')

auth_keys = {
    'SAGE_SES_SECRET_ID', 'SAGE_SES_SECRET_KEY',
    'SAGE_CAPTCHA_SECRET_ID', 'SAGE_CAPTCHA_SECRET_KEY', 'SAGE_CAPTCHA_APP_SECRET_KEY',
    'SAGE_GOOGLE_CLIENT_SECRET', 'SAGE_SMS_SECRET_ID', 'SAGE_SMS_SECRET_KEY',
    'SAGE_OIDC_CLIENT_SECRET', 'SAGE_STORE_REVIEW_KEY',
    'SAGE_STORE_SENTIMENT_ENGINE_KEY', 'SAGE_STORE_SENTIMENT_LLM_API_KEY',
    'SAGE_STORE_SAGEPACK_PRIVATE_KEY_FILE',
    'SAGE_BRIDGE_API_KEY', 'SAGE_BRIDGE_HMAC_SECRET',
    'SAGE_LOGTO_MANAGEMENT_CLIENT_ID', 'SAGE_LOGTO_MANAGEMENT_CLIENT_SECRET',
}

SAGEPACK_KEY_FIXED_ERROR = 'Store packaging signing key is invalid, unreadable or incomplete.'


def _read_secret(name, secrets_dir=SECRETS_DIR):
    value = (secrets_dir / name).read_bytes().decode('utf-8').rstrip('\r\n')
    if not value:
        raise RuntimeError(f'{name} must not be empty')
    return value


def _load_auth_credentials(secrets_dir=SECRETS_DIR):
    auth_path = secrets_dir / 'auth_credentials.json'
    credentials = {}
    # No mount is needed for the original, fully closed deployment or migrations.
    if auth_path.exists():
        metadata = auth_path.lstat()
        if (not stat.S_ISREG(metadata.st_mode) or metadata.st_uid != os.geteuid()
                or stat.S_IMODE(metadata.st_mode) & 0o077 or metadata.st_size > 16384):
            raise ValueError
        credentials = json.loads(auth_path.read_text(encoding='utf-8'))
        if not isinstance(credentials, dict) or set(credentials) - auth_keys:
            raise ValueError
        if any(not isinstance(value, str) or not value.strip() or len(value) > 4096
               or any(ord(char) < 32 or ord(char) == 127 for char in value)
               for value in credentials.values()):
            raise ValueError
        os.environ.update(credentials)
    return credentials


def _validate_sagepack_private_key_file(path_value):
    if not isinstance(path_value, str) or not path_value.strip():
        raise ValueError
    path = Path(path_value.strip())
    metadata = path.lstat()
    if (not stat.S_ISREG(metadata.st_mode) or metadata.st_uid != os.geteuid()
            or stat.S_IMODE(metadata.st_mode) != 0o400
            or metadata.st_size <= 0 or metadata.st_size > 16384):
        raise ValueError
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    key = serialization.load_pem_private_key(path.read_bytes(), password=None)
    if not isinstance(key, Ed25519PrivateKey):
        raise ValueError


def _validate_production_sagepack_key(argv):
    if os.environ.get('SAGE_ENV') != 'production':
        return
    if 'manage.py' in argv and 'migrate' in argv:
        # Closed-loop migrations serve no Store artifacts and stay runnable without the key.
        return
    try:
        _validate_sagepack_private_key_file(os.environ.get('SAGE_STORE_SAGEPACK_PRIVATE_KEY_FILE', ''))
    except Exception:
        # Parser errors can embed PEM text: never print the original exception.
        sys.exit(SAGEPACK_KEY_FIXED_ERROR)


def main(argv=None, *, secrets_dir=SECRETS_DIR):
    for name, filename in (('SAGE_SECRET_KEY', 'django_key'), ('SAGE_DB_PASSWORD', 'db_password')):
        os.environ[name] = _read_secret(filename, secrets_dir)
    try:
        credentials = _load_auth_credentials(secrets_dir)
        for gate, required in (
                ('SAGE_AUTH_EMAIL_ENABLED', ('SAGE_SES_SECRET_ID', 'SAGE_SES_SECRET_KEY')),
                ('SAGE_AUTH_CAPTCHA_ENABLED', ('SAGE_CAPTCHA_SECRET_ID', 'SAGE_CAPTCHA_SECRET_KEY',
                                              'SAGE_CAPTCHA_APP_SECRET_KEY')),
                ('SAGE_AUTH_GOOGLE_ENABLED', ('SAGE_GOOGLE_CLIENT_SECRET',)),
                ('SAGE_AUTH_PHONE_ENABLED', ('SAGE_SMS_SECRET_ID', 'SAGE_SMS_SECRET_KEY')),
                ('SAGE_AUTH_OIDC_ENABLED', ('SAGE_OIDC_CLIENT_SECRET',))):
            if os.environ.get(gate) == '1' and (
                    any(not credentials.get(key) for key in required)):
                raise ValueError
    except (OSError, UnicodeError, ValueError, TypeError):
        # Parser errors can contain credential text: never print the original exception.
        sys.exit('Authentication credential file is invalid, unreadable or incomplete.')
    args = sys.argv[1:] if argv is None else argv
    if len(args) < 1:
        raise RuntimeError('An application command is required')
    _validate_production_sagepack_key(args)
    os.execvp(args[0], args)


if __name__ == '__main__':
    main()
