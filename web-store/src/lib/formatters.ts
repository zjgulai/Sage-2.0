export function formatCreditsText(amount: number): string {
  const safe = Number.isFinite(amount) ? amount : 0;
  const formatted = safe.toLocaleString('en-US');
  return safe === 0 ? '0 credit' : `${formatted} credits`;
}
