#!/usr/bin/env python3
"""Apply the 2026-11-29 fix-round page changes to site/index.html.

Changes:
1. CSS: .pack-bar progress bar, .tag-chip, .svc-addr styles.
2. Helpers: fmtSize + sizeText.
3. Search haystack: category / machines / description / service_address.
4. List cards: show measured size in the meta line.
5. Detail view: size line, category+machine chips, service address
   (or 待核实 for service categories), detailed description section.
6. startPackage rewrite: timer from click (no hardcoded 0分00秒),
   stage labels, pulling byte progress, compressing % + bar,
   ETA from measured size, 5s polling, retry on error.
7. offlineLinksHtml: size next to each pack button, progress bar element,
   updated note; takes img param. tryDecrypt passes img.
8. Comment: packager now sends CORS headers (space calls it directly).
All replacements must match exactly once; aborts otherwise.
"""
import sys

P = "/home/hatch/workspace/image-platform/site/index.html"
src = open(P, encoding="utf-8").read()

EDITS = []

# 1. CSS
EDITS.append((
    "  .offline-row .pack-result { flex-basis: 100%; margin-top: 6px; font-size: 13px; }",
    "  .offline-row .pack-result { flex-basis: 100%; margin-top: 6px; font-size: 13px; }\n"
    "  .pack-bar { flex-basis: 100%; height: 6px; background: #eaecf0; border-radius: 999px; overflow: hidden; display: none; margin-top: 2px; }\n"
    "  .pack-bar.on { display: block; }\n"
    "  .pack-bar i { display: block; height: 100%; background: #0E7C66; width: 0%; }\n"
    "  .tag-chip { display: inline-block; border: 1px solid #d0d5dd; border-radius: 999px; padding: 3px 10px; font-size: 12px; color: #344054; margin: 0 6px 6px 0; background: #f9fafb; }\n"
    "  .tag-chip.cat { border-color: #0E7C66; color: #0E7C66; background: #e6f4f1; }\n"
    "  .svc-addr { font-size: 14px; }\n"
    "  .svc-addr code { background: #f2f4f7; border-radius: 6px; padding: 2px 8px; font-size: 13px; }\n"
    "  .svc-addr button { border: 1px solid #d0d5dd; background: #fff; border-radius: 8px; padding: 4px 10px; cursor: pointer; font-size: 13px; margin-left: 6px; }",
))

# 2. size helpers (after detailFor)
EDITS.append((
    "function detailFor(img) { return details[img.name + '@' + img.tag] || details[img.name] || null; }",
    "function detailFor(img) { return details[img.name + '@' + img.tag] || details[img.name] || null; }\n"
    "\n"
    "/* ---- measured image sizes (site/images.json `size`, layers sum) ---- */\n"
    "function fmtSize(bytes) {\n"
    "  if (bytes == null) return '';\n"
    "  if (bytes >= 1073741824) return (bytes / 1073741824).toFixed(2) + ' GB';\n"
    "  if (bytes >= 1048576) return Math.round(bytes / 1048576) + ' MB';\n"
    "  if (bytes >= 1024) return Math.round(bytes / 1024) + ' KB';\n"
    "  return bytes + ' B';\n"
    "}\n"
    "function sizeText(img) {\n"
    "  const s = img.size || {};\n"
    "  const parts = [];\n"
    "  if (s.amd64 != null) parts.push('amd64 ' + fmtSize(s.amd64));\n"
    "  if (s.arm64 != null) parts.push('arm64 ' + fmtSize(s.arm64));\n"
    "  return parts.join(' · ');\n"
    "}",
))

# 3. search haystack
EDITS.append((
    "  const usageLabels = d && d.usage ? d.usage.map(u => u.label).join(' ') : '';\n"
    "  const hay = [img.name, img.tag, d && d.purpose ? d.purpose : '', usageLabels].join(' ').toLowerCase();",
    "  const usageLabels = d && d.usage ? d.usage.map(u => u.label).join(' ') : '';\n"
    "  const hay = [img.name, img.tag, d && d.purpose ? d.purpose : '', usageLabels,\n"
    "    d && d.category ? d.category : '', d && d.machines ? d.machines.join(' ') : '',\n"
    "    d && d.description ? d.description : '', d && d.service_address ? d.service_address : ''].join(' ').toLowerCase();",
))

# 4. list card meta: add size
EDITS.append((
    "      <div class=\"meta\">来源：${escapeHtml(img.source || '')}${img.digest ? '<br>digest：' + escapeHtml(img.digest) : ''}</div>",
    "      <div class=\"meta\">来源：${escapeHtml(img.source || '')}${sizeText(img) ? '<br>大小：' + escapeHtml(sizeText(img)) : ''}${img.digest ? '<br>digest：' + escapeHtml(img.digest) : ''}</div>",
))

# 5a. detail view: compute tags/service/description before innerHTML
EDITS.append((
    "  const usageHtml = d && d.usage ? d.usage.map(u => {",
    "  const tagsHtml = (d && (d.category || (d.machines && d.machines.length))) ? `<div style=\"margin-top:10px\">${d.category ? `<span class=\"tag-chip cat\">${escapeHtml(d.category)}</span>` : ''}${(d.machines || []).map(m => `<span class=\"tag-chip\">${escapeHtml(m)}</span>`).join('')}</div>` : '';\n"
    "  const svcHtml = d && d.service_address ? `<h3>服务地址</h3><p class=\"svc-addr\"><code>${escapeHtml(d.service_address)}</code><button data-copy-code=\"${escapeHtml(d.service_address)}\">复制</button></p>`\n"
    "    : (d && d.category && d.category !== '基础镜像' ? `<h3>服务地址</h3><p class=\"note\">待核实</p>` : '');\n"
    "  const descHtml = (d && d.description && d.description !== d.purpose) ? `<h3>详细说明</h3><p>${escapeHtml(d.description)}</p>` : '';\n"
    "  const sizeLine = sizeText(img) ? `<p class=\"note\">大小：${escapeHtml(sizeText(img))}</p>` : '';\n"
    "  const usageHtml = d && d.usage ? d.usage.map(u => {",
))

# 5b. detail view template: size line + tags + service + description
EDITS.append((
    "    <p class=\"note\">架构：${d && d.arch ? escapeHtml(d.arch) : 'amd64 / arm64'}${img.digest ? ' · digest：' + escapeHtml(img.digest) : ''}</p>\n"
    "    <div class=\"registry detail-reg\">${regRow}</div>\n"
    "    <h3>用途</h3>\n"
    "    <p>${d && d.purpose ? escapeHtml(d.purpose) : '暂无详情'}</p>",
    "    <p class=\"note\">架构：${d && d.arch ? escapeHtml(d.arch) : 'amd64 / arm64'}${img.digest ? ' · digest：' + escapeHtml(img.digest) : ''}</p>\n"
    "    ${sizeLine}\n"
    "    <div class=\"registry detail-reg\">${regRow}</div>\n"
    "    <h3>用途</h3>\n"
    "    <p>${d && d.purpose ? escapeHtml(d.purpose) : '暂无详情'}</p>\n"
    "    ${tagsHtml}\n"
    "    ${svcHtml}\n"
    "    ${descHtml}",
))

# 6. startPackage rewrite (whole function, from signature to its closing brace
#    before "function offlineLinksHtml")
OLD_START = "async function startPackage(btn) {"
OLD_END = "\n}\n\nfunction offlineLinksHtml(urls) {"
i0 = src.index(OLD_START)
i1 = src.index(OLD_END)
OLD_FN = src[i0:i1 + 2]  # include closing "}\n"
NEW_FN = """async function startPackage(btn) {
  const row = btn.closest('.offline-row');
  const statusEl = row.querySelector('.pack-status');
  const resultEl = row.querySelector('.pack-result');
  const barEl = row.querySelector('.pack-bar');
  const barFill = barEl ? barEl.querySelector('i') : null;
  const desc = JSON.parse(btn.dataset.desc);
  const arch = btn.dataset.arch;
  const archSize = desc.size && desc.size[arch];
  // 实测拉取速率约 3.5 MB/s（agentes 857MB 约 240 秒）；+20 秒压缩/校验余量
  const estSec = archSize ? Math.max(15, Math.round(archSize / (3.5 * 1048576)) + 20) : null;
  btn.disabled = true;
  btn.textContent = '打包中…';
  resultEl.innerHTML = '';
  if (barEl) { barEl.classList.remove('on'); if (barFill) barFill.style.width = '0%'; }
  const t0 = Date.now(); // 点击时刻起计时；状态切换不重置
  const POLL_MS = 5000;
  const TIMEOUT_MS = 45 * 60 * 1000; // 大镜像打包 11 分钟以上，留足余量
  const setStatus = (txt, isErr) => {
    statusEl.textContent = txt;
    statusEl.classList.toggle('err', !!isErr);
  };
  const setBar = (ratio) => {
    if (!barEl) return;
    if (ratio == null) { barEl.classList.remove('on'); return; }
    barEl.classList.add('on');
    if (barFill) barFill.style.width = Math.round(Math.min(1, Math.max(0, ratio)) * 100) + '%';
  };
  const fmtEst = (sec) => {
    if (sec == null) return '';
    if (sec < 60) return '约 ' + Math.max(1, Math.round(sec)) + ' 秒';
    return '约 ' + Math.floor(sec / 60) + ' 分' + (Math.round(sec % 60) ? String(Math.round(sec % 60)).padStart(2, '0') + ' 秒' : '');
  };
  const fmtRemain = (sec) => {
    if (sec == null || sec <= 0) return '';
    return ' · 预计还需 ' + fmtEst(sec);
  };
  const STAGE_LABEL = { queued: '排队中', pulling: '拉取镜像中', compressing: '压缩打包中', verifying: '校验中', done: '已就绪', error: '失败', building: '打包中', ready: '已就绪' };
  const renderStatus = (st) => {
    const elapsed = (Date.now() - t0) / 1000;
    const stage = st.stage || st.status;
    const label = STAGE_LABEL[stage] || stage || '打包中';
    let extra = '';
    // 拉取阶段 tar 里是未解压的层、体积会超过预期：只报字节数，不报百分比
    if (stage === 'pulling' && st.progress_bytes != null && st.expected_bytes) {
      extra = ' · 已拉取 ' + fmtSize(st.progress_bytes) + ' / 预计 ' + fmtSize(st.expected_bytes);
    } else if (st.progress != null && (stage === 'compressing' || stage === 'verifying')) {
      extra = ' · ' + Math.round(st.progress * 100) + '%';
    }
    let remain = '';
    if (st.progress != null && st.progress > 0.05 && (stage === 'compressing' || stage === 'verifying')) {
      remain = fmtRemain(elapsed * (1 - st.progress) / st.progress);
    } else if (estSec != null) {
      remain = fmtRemain(estSec - elapsed);
    }
    setStatus(label + extra + ' · 已等待 ' + fmtElapsed(Date.now() - t0) + remain);
    setBar((st.progress != null && (stage === 'compressing' || stage === 'verifying')) ? st.progress : null);
  };
  try {
    let r = await packagerFetch('/package', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name: desc.name, tag: desc.tag, arch }),
    });
    if (r.status === 429) throw new Error('请求太频繁，请稍后再试');
    if (!r.ok) {
      const t = await r.text().catch(() => '');
      throw new Error('下单失败（' + r.status + '）' + (t ? '：' + t : ''));
    }
    const job = await r.json();
    if (job.status === 'ready') {
      finishReady(job);
      return;
    }
    setStatus('排队中 · 已等待 ' + fmtElapsed(Date.now() - t0) + (estSec != null ? ' · 预计 ' + fmtEst(estSec) : ''));
    const timer = setInterval(async () => {
      if (Date.now() - t0 > TIMEOUT_MS) {
        clearInterval(timer);
        setStatus('打包超时（已等 45 分钟），请稍后重新点「打包下载」', true);
        setBar(null);
        btn.disabled = false;
        btn.textContent = '打包下载';
        return;
      }
      try {
        const rs = await packagerFetch('/status/' + job.job_id);
        if (!rs.ok) {
          const t = await rs.text().catch(() => '');
          throw new Error('查询失败（' + rs.status + '）' + (t ? '：' + t : ''));
        }
        const st = await rs.json();
        if (st.status === 'ready') {
          clearInterval(timer);
          finishReady(st);
        } else if (st.status === 'error') {
          clearInterval(timer);
          setStatus('打包失败：' + (st.error || '未知错误'), true);
          setBar(null);
          btn.disabled = false;
          btn.textContent = '重新打包';
        } else {
          renderStatus(st);
        }
      } catch (e) {
        clearInterval(timer);
        setStatus(e.message || '查询失败', true);
        setBar(null);
        btn.disabled = false;
        btn.textContent = '重新打包';
      }
    }, POLL_MS);
    function finishReady(st) {
      const url = (desc.endpoint || 'https://packager.chatgpt.us.kg') + st.download_url + '?token=' + encodeURIComponent(packagerToken);
      const fname = st.filename || (desc.name + '-' + desc.tag + '_' + arch + '.tar.gz');
      const size = st.size ? '（' + fmtSize(st.size) + '）' : '';
      resultEl.innerHTML = `<a class="dl-link" href="${escapeHtml(url)}" download="${escapeHtml(fname)}">下载 ${escapeHtml(fname)}</a>${escapeHtml(size)}`;
      setStatus('已就绪，用时 ' + fmtElapsed(Date.now() - t0));
      setBar(null);
      btn.textContent = '已就绪';
    }
  } catch (e) {
    setStatus(e.message || '下单失败', true);
    setBar(null);
    btn.disabled = false;
    btn.textContent = '打包下载';
  }
}
"""
EDITS.append((OLD_FN, NEW_FN))

# 7a. offlineLinksHtml signature + on-demand rows (size + progress bar + note)
EDITS.append((
    "function offlineLinksHtml(urls) {\n  const rows = [];\n  const cnb = urls.cnb || {};\n  if (cnb.ondemand) {\n    // 按需打包：每架构一个打包按钮，ready 后才出下载链接\n    const desc = JSON.stringify({ endpoint: cnb.endpoint || 'https://packager.chatgpt.us.kg', name: cnb.name, tag: cnb.tag });\n    for (const arch of (cnb.arches || ['amd64'])) {\n      rows.push(`<div class=\"offline-row\"><span class=\"lbl\">CNB · ${escapeHtml(arch)}</span><button data-pack data-arch=\"${escapeHtml(arch)}\" data-desc='${escapeHtml(desc)}'>打包下载</button><span class=\"pack-status\"></span><div class=\"pack-result\"></div></div>`);\n    }\n    rows.push(`<div class=\"offline-note\">离线包按需打包：点「打包下载」后请稍等，大镜像可能要十几分钟；链接生成后请尽快保存——<b>下完一次文件就删了，请保存好；再下要重打</b>。用法：下载 .tar.gz 后执行 <code>docker load &lt; 文件名</code></div>`);",
    "function offlineLinksHtml(urls, img) {\n  const rows = [];\n  const cnb = urls.cnb || {};\n  const imgSize = (img && img.size) || {};\n  if (cnb.ondemand) {\n    // 按需打包：每架构一个打包按钮，ready 后才出下载链接；按钮旁标压缩包大小\n    const desc = JSON.stringify({ endpoint: cnb.endpoint || 'https://packager.chatgpt.us.kg', name: cnb.name, tag: cnb.tag, size: imgSize });\n    for (const arch of (cnb.arches || ['amd64'])) {\n      const sz = imgSize[arch] != null ? ' · ' + fmtSize(imgSize[arch]) : '';\n      rows.push(`<div class=\"offline-row\"><span class=\"lbl\">CNB · ${escapeHtml(arch)}${escapeHtml(sz)}</span><button data-pack data-arch=\"${escapeHtml(arch)}\" data-desc='${escapeHtml(desc)}'>打包下载</button><span class=\"pack-status\"></span><div class=\"pack-bar\"><i></i></div><div class=\"pack-result\"></div></div>`);\n    }\n    rows.push(`<div class=\"offline-note\">离线包按需打包：按钮旁标了压缩包大小；小镜像几秒就好，大镜像（如 857MB）要几分钟，打包时会显示阶段和进度；链接生成后请尽快保存——<b>下完一次文件就删了，请保存好；再下要重打</b>。用法：下载 .tar.gz 后执行 <code>docker load &lt; 文件名</code></div>`);",
))

# 7b. tryDecrypt passes img
EDITS.append((
    "    const urls = await decryptOffline(img.offline, pwInput.value);\n    packagerPassword = pwInput.value; // 只放内存，供 /auth 用，不持久化\n    const html = offlineLinksHtml(urls);",
    "    const urls = await decryptOffline(img.offline, pwInput.value);\n    packagerPassword = pwInput.value; // 只放内存，供 /auth 用，不持久化\n    const html = offlineLinksHtml(urls, img);",
))

# 8. CORS comment update
EDITS.append((
    "   API calls go through the same-origin /packager rewrite (site/vercel.json):\n"
    "   the packager sends no CORS headers, so the browser cannot call it\n"
    "   directly. The final download link points at the packager origin with\n"
    "   ?token= (a plain navigation download, not subject to CORS). */",
    "   API calls go through the same-origin /packager rewrite (site/vercel.json).\n"
    "   The packager also sends CORS headers (Access-Control-Allow-Origin: *),\n"
    "   so the space (client-only, no rewrite) can call it directly.\n"
    "   The final download link points at the packager origin with\n"
    "   ?token= (a plain navigation download, not subject to CORS). */",
))

for i, (old, new) in enumerate(EDITS):
    n = src.count(old)
    if n != 1:
        print(f"EDIT {i}: match count {n}, aborting")
        sys.exit(1)
    src = src.replace(old, new)

open(P, "w", encoding="utf-8").write(src)
print(f"applied {len(EDITS)} edits OK")
