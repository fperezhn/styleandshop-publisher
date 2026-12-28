// Cloudflare Worker: starts the "Publish due posts" GitHub workflow every 5 minutes.
// GitHub's own schedule is best-effort and can skip hours; Cloudflare cron triggers run on time.
// Secret GITHUB_TOKEN: fine-grained token with "Actions: Read and write" on this repository only.
export default {
  async scheduled(event, env, ctx) {
    ctx.waitUntil(dispatch(env));
  },
  // Visiting the worker URL shows whether the last call worked (no secrets shown).
  async fetch(request, env) {
    const res = await dispatch(env);
    return new Response(`GitHub answered ${res.status}`, { status: res.ok ? 200 : 502 });
  },
};

async function dispatch(env) {
  const repo = env.GITHUB_REPO || "fperezhn/styleandshop-publisher";
  const res = await fetch(`https://api.github.com/repos/${repo}/actions/workflows/publish.yml/dispatches`, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${env.GITHUB_TOKEN}`,
      Accept: "application/vnd.github+json",
      "User-Agent": "styleandshop-publisher-cron",
      "X-GitHub-Api-Version": "2022-11-28",
    },
    body: JSON.stringify({ ref: "main", inputs: { dry_run: "false" } }),
  });
  if (!res.ok) console.log("dispatch failed", res.status, await res.text());
  return res;
}
