// Sunrise, sunset and the moon, worked out here (NOAA's solar equations and a
// mean lunation), so the page needs no weather service to know them.
const RAD = Math.PI / 180;

// minutes after local midnight, for the date's own UTC offset (in minutes)
export function sunTimes(y, m, d, lat, lon, offsetMin) {
  const n = Math.round((Date.UTC(y, m - 1, d) - Date.UTC(y, 0, 1)) / 86400000) + 1;
  const g = (2 * Math.PI / 365) * (n - 1);
  const eq = 229.18 * (0.000075 + 0.001868 * Math.cos(g) - 0.032077 * Math.sin(g) - 0.014615 * Math.cos(2 * g) - 0.040849 * Math.sin(2 * g));
  const decl = 0.006918 - 0.399912 * Math.cos(g) + 0.070257 * Math.sin(g) - 0.006758 * Math.cos(2 * g) + 0.000907 * Math.sin(2 * g) - 0.002697 * Math.cos(3 * g) + 0.00148 * Math.sin(3 * g);
  const cosH = Math.cos(90.833 * RAD) / (Math.cos(lat * RAD) * Math.cos(decl)) - Math.tan(lat * RAD) * Math.tan(decl);
  const ha = Math.acos(Math.max(-1, Math.min(1, cosH))) / RAD;
  return { rise: 720 - 4 * (lon + ha) - eq + offsetMin, set: 720 - 4 * (lon - ha) - eq + offsetMin };
}

// round to the minute first, so 6:59.7 reads 7:00 (not 6:60)
export const clock = (min) => {
  const t = Math.round(min), h = Math.floor(t / 60), mm = t % 60;
  return `${((h + 11) % 12) + 1}:${String(mm).padStart(2, "0")}`;
};

const NEW = Date.UTC(2000, 0, 6, 18, 14);
const LUNATION = 29.530588853 * 86400000;
export const moonAge = (ms) => ((((ms - NEW) % LUNATION) + LUNATION) % LUNATION) / 86400000;

export function moonName(ms) {
  const a = moonAge(ms);
  const names = ["New moon", "Waxing crescent", "First quarter", "Waxing gibbous", "Full moon", "Waning gibbous", "Last quarter", "Waning crescent"];
  return names[Math.floor(((a / 29.530588853) * 8 + 0.5)) % 8];
}

// the quarter (new, first quarter, full, last quarter) whose instant falls in [from, to)
export function quarterIn(from, to) {
  const start = Math.floor((from - NEW) / LUNATION);
  const names = ["New moon", "First quarter", "Full moon", "Last quarter"];
  for (let k = start; k <= start + 1; k++) {
    for (let q = 0; q < 4; q++) {
      const t = NEW + (k + q / 4) * LUNATION;
      if (t >= from && t < to) return { name: names[q], at: t };
    }
  }
  return null;
}

// Equinoxes and solstices (Meeus' mean formulas; within an hour or so, plenty
// for naming the day). Northern-hemisphere names.
const SEASONS = {
  3: ["Spring equinox", [2451623.80984, 365242.37404, 0.05169, -0.00411, -0.00057]],
  6: ["Summer solstice", [2451716.56767, 365241.62603, 0.00325, 0.00888, -0.0003]],
  9: ["Autumn equinox", [2451810.21715, 365242.01767, -0.11575, 0.00337, 0.00078]],
  12: ["Winter solstice", [2451900.05952, 365242.74049, -0.06223, -0.00823, 0.00032]],
};
export function seasonIn(year, month) {
  const s = SEASONS[month];
  if (!s) return null;
  const Y = (year - 2000) / 1000;
  const [a, b, c, d, e] = s[1];
  const jde = a + b * Y + c * Y * Y + d * Y ** 3 + e * Y ** 4;
  return { name: s[0], at: (jde - 2440587.5) * 86400000 };
}
