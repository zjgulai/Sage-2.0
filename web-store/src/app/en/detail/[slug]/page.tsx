import React from 'react';
import type { Metadata } from 'next';
import {
  PRE_RENDERED_DETAIL_SLUGS,
  resolveCatalogItemBySlug,
} from '@/lib/static-slugs';
import { StaticSlugDetailPageView } from '@/components/views/StoreRouteViews';

export const dynamicParams = false;

export function generateStaticParams(): { slug: string }[] {
  return PRE_RENDERED_DETAIL_SLUGS.map((slug) => ({ slug }));
}

export async function generateMetadata({
  params,
}: {
  readonly params: Promise<{ slug: string }>;
}): Promise<Metadata> {
  const { slug } = await params;
  const item = resolveCatalogItemBySlug(slug);
  return {
    title: item.nameEn,
    description: item.summaryEn,
  };
}

export default async function EnDetailSlugPage({
  params,
}: {
  readonly params: Promise<{ slug: string }>;
}): Promise<React.JSX.Element> {
  const { slug } = await params;
  return <StaticSlugDetailPageView locale="en" slug={slug} />;
}
