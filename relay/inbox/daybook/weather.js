// The week's forecast for the corner of each day page (Open-Meteo, no key,
// the same service Field Weather uses). Missing weather is never an error.
const SKY = [[0, "Clear"], [1, "Mostly clear"], [2, "Partly cloudy"], [3, "Cloudy"], [45, "Fog"], [51, "Drizzle"], [61, "Rain"], [71, "Snow"], [80, "Showers"], [95, "Storms"]];
const sky = (code) => SKY.reduce((name, [c, n]) => (code >= c ? n : name), "Clear");

export async function forecast(place, timeZone, fetchImpl = fetch) {
  try {
    const u = `https://api.open-meteo.com/v1/forecast?latitude=${place.lat}&longitude=${place.lon}&daily=weather_code,temperature_2m_max,temperature_2m_min&temperature_unit=${place.units === "C" ? "celsius" : "fahrenheit"}&timezone=${encodeURIComponent(timeZone)}&forecast_days=7`;
    const res = await fetchImpl(u, { signal: AbortSignal.timeout(20000) });
    if (!res.ok) return {};
    const d = (await res.json()).daily;
    const out = {};
    d.time.forEach((t, i) => (out[t] = { sky: sky(d.weather_code[i]), hi: Math.round(d.temperature_2m_max[i]), lo: Math.round(d.temperature_2m_min[i]) }));
    return out;
  } catch {
    return {};
  }
}
