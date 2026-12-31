export function pageHref(slug: string, isEn: boolean, suffix = ""): string {
  return `/pages/${slug}${isEn ? "-en" : ""}.html${suffix}`;
}

export function storeHref(isEn: boolean): string {
  return isEn ? "/store/en/" : "/store/";
}

export function authHref(isEn: boolean): string {
  return `/pages/auth${isEn ? "-en" : ""}.html?return=${encodeURIComponent(isEn ? "/index-en.html" : "/")}`;
}
