// Keep existing collection result links valid. A plain database URL means all countries.
export const LEAD_DATABASE = '/leads/database';
export const MY_LEAD_DATABASE = LEAD_DATABASE + '?scope=my';

export const VN_LEAD_DATABASE = LEAD_DATABASE + '?scope=vn';
export const CN_LEAD_DATABASE = LEAD_DATABASE + '?scope=cn';
export const countryLabels = {sg:'新加坡', my:'马来西亚',vn:'越南',cn:'中国大陆'} as const;
export type Country = keyof typeof countryLabels;
export const countries = Object.keys(countryLabels) as Country[];

export function selectedCountries(params:URLSearchParams) {
  const selected = params.get('scope')?.split(',');
  return countries.filter(code=>selected?.includes(code));
}
