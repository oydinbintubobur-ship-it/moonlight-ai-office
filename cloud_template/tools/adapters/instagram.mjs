// Расмий Instagram Graph API (Content Publishing, Reels). ЭСЛАТМА: калитлар йўқ, шунинг учун ТЕСТ ҚИЛИНМАГАН.
// Талаб: IG_USER_ID, IG_ACCESS_TOKEN (GitHub Secrets) ва item.public_url (Meta видеони ўзи юклаб олади).
export async function publish({ acct, item }) {
  const uid = process.env.IG_USER_ID, tok = process.env.IG_ACCESS_TOKEN;
  const perm = (m) => Object.assign(new Error(m), { kind: "permanent" });
  if (!uid || !tok) throw perm("IG_USER_ID / IG_ACCESS_TOKEN йўқ (Secrets созланмаган)");
  if (!item.public_url) throw perm("видеонинг очиқ URL манзили йўқ");
  const base = "https://graph.facebook.com/v21.0", kind = (s) => (s === 429 || s === 4 || s === 17 || s >= 500 ? "rate_limit" : "permanent");
  const call = async (path, body) => { const r = await fetch(base + path, { method: body ? "POST" : "GET", body: body && new URLSearchParams({ ...body, access_token: tok }) }); const j = await r.json(); if (!r.ok) throw Object.assign(new Error(j.error?.message || r.status), { kind: kind(j.error?.code || r.status) }); return j; };
  const c = await call(`/${uid}/media`, { media_type: "REELS", video_url: item.public_url, caption: item.caption || "", share_to_feed: "true" });
  for (let i = 0; i < 30; i++) { const s = await call(`/${c.id}?fields=status_code&access_token=${tok}`); if (s.status_code === "FINISHED") break; if (s.status_code === "ERROR") throw perm("Meta видеони қайта ишлай олмади"); await new Promise((r) => setTimeout(r, 10000)); }
  const p = await call(`/${uid}/media_publish`, { creation_id: c.id });
  const m = await call(`/${p.id}?fields=permalink&access_token=${tok}`);
  return { post_id: p.id, url: m.permalink };
}
