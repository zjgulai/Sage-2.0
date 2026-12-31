import Link from "next/link";

export default function NotFound() {
  return (
    <div className="flex min-h-screen flex-col bg-hero-bg text-hero-fg">
      <main id="main" className="mx-auto flex w-full max-w-[720px] flex-1 flex-col items-center justify-center px-6 py-20 text-center">
        <img
          src="/assets/brand/sage-logo-website.svg"
          alt="Sage"
          width={102}
          height={44}
          className="h-9 w-auto object-contain"
        />
        <p className="mt-8 text-xs font-semibold tracking-widest uppercase text-hero-silver">
          404 · Page Not Found
        </p>
        <h1 className="mt-3 text-2xl font-semibold text-hero-fg sm:text-3xl">
          未找到你访问的页面
        </h1>
        <p className="mt-3 max-w-[44ch] text-sm leading-relaxed text-hero-muted">
          该页面可能已移动或链接有误。你可以返回 Sage 中文首页或英文首页继续浏览。
        </p>
        <div className="mt-8 flex flex-wrap items-center justify-center gap-3">
          <Link
            href="/"
            className="inline-flex min-h-11 items-center rounded-lg bg-primary px-5 text-sm font-medium text-primary-foreground transition-colors hover:bg-primary-hover"
          >
            返回首页
          </Link>
          <a
            href="/index-en.html"
            className="inline-flex min-h-11 items-center rounded-lg border border-hero-silver/30 px-5 text-sm font-medium text-hero-fg transition-colors hover:bg-hero-surface"
          >
            English Home
          </a>
        </div>
      </main>
      <footer className="border-t border-white/10 py-6 text-center text-xs text-hero-muted">
        <div className="mx-auto flex max-w-[1260px] flex-wrap items-center justify-center gap-x-6 gap-y-2 px-5">
          <span lang="zh-CN">© 2026 深圳市众妙之门科技有限公司</span>
          <a
            href="https://beian.miit.gov.cn/"
            target="_blank"
            rel="noopener noreferrer"
            lang="zh-CN"
            className="hover:text-hero-fg"
          >
            粤ICP备2026173751号
          </a>
        </div>
      </footer>
    </div>
  );
}
