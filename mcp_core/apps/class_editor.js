// The diagram tab edits a strict subset of PlantUML. Never discard unknown syntax.
const classEditor = (() => {
  const root = $("class-work"),
    q = (s) => root.querySelector(s),
    el = (id) => q("#" + id),
    board = el("drawing"),
    src = SOURCE_EDIT,
    nl = String.fromCharCode(10);
  function parse(code) {
    const classes = [],
      edges = [],
      names = new Set();
    let body = null;
    for (const raw of code.trim().split(nl)) {
      const line = raw.trim();
      if (!line) continue;
      if (body) {
        if (line === "}") body = null;
        else if (/[{}@!]/.test(line) || line.length > 128) return null;
        else body.push(line);
        continue;
      }
      if (line === "@startuml" || line === "@enduml") continue;
      const decl = /^class\s+([A-Za-z_]\w{0,63})\s*(\{)?$/.exec(line);
      if (decl) {
        if (names.has(decl[1])) return null;
        names.add(decl[1]);
        const members = [];
        classes.push([decl[1], members]);
        if (decl[2]) body = members;
        continue;
      }
      const edge =
        /^(\w+)\s*(-->|--\|>|\.\.>|\.\.\|>|\*--|o--)\s*(\w+)(?:\s*:\s*([^<>@!]{1,18}))?$/.exec(
          line,
        );
      if (!edge || edge[1] === edge[3]) return null;
      edges.push([edge[1], edge[2], edge[3], edge[4] || ""]);
    }
    if (body || edges.some(([a, , b]) => !names.has(a) || !names.has(b)))
      return null;
    return { classes, edges };
  }
  const types = {
    "-->": "Association",
    "--|>": "Inheritance",
    "..>": "Dependency",
    "..|>": "Realization",
    "*--": "Composition",
    "o--": "Aggregation",
  };
  const opt = (s, t, v) => s.add(new Option(t, v));
  Object.entries(types).forEach(([k, v]) => opt(el("kind"), v, k));
  let model,
    history = [],
    svg,
    owner,
    lastSource;
  const error = q("[role=alert]"),
    pick = el("pick"),
    from = el("from"),
    to = el("to");
  function save() {
    src.value = lastSource = serialize();
    rememberDraft();
    setStatus("Draft ready for export", "ok");
  }
  function mode(rel) {
    q(".viz-controls").hidden = rel;
    el("relationships").hidden = !rel;
    el("mode").textContent = rel ? "Classes" : "Relationships";
    error.textContent = "";
    notifySize();
  }
  el("mode").onclick = () => mode(el("relationships").hidden);
  function change(fn) {
    if (history.length >= 50) history.shift();
    history.push(JSON.stringify(model));
    fn();
    save();
    refresh();
  }
  function edit() {
    const c = model.classes.find((c) => c[0] === pick.value);
    el("name").value = c?.[0] || "";
    el("members").value = c?.[1].join(nl) || "";
    el("add").textContent = c ? "Save class" : "Add class";
    el("remove").hidden = !c;
  }
  pick.onchange = edit;
  el("add").onclick = () => {
    const n = el("name").value.trim(),
      old = pick.value,
      m = el("members")
        .value.split(nl)
        .map((v) => v.trim())
        .filter(Boolean);
    if (
      !/^[a-zA-Z_]\w*$/.test(n) ||
      model.classes.some(([a]) => a === n && a !== old)
    )
      return (error.textContent =
        "Use a unique class name beginning with a letter or underscore.");
    if (m.some((v) => v.length > 128 || /[{}@!]/.test(v)))
      return (error.textContent =
        "Keep members to 128 characters each and omit braces, @ and !.");
    change(() => {
      if (old) {
        model.classes[model.classes.findIndex((c) => c[0] === old)] = [n, m];
        model.edges.forEach((e) => {
          for (const i of [0, 2]) if (e[i] === old) e[i] = n;
        });
      } else model.classes.push([n, m]);
    });
    to.value = n;
    if (from.value === n)
      from.value = model.classes.find((c) => c[0] !== n)?.[0] || n;
  };
  el("remove").onclick = () =>
    change(() => {
      const n = pick.value;
      model.classes = model.classes.filter((c) => c[0] !== n);
      model.edges = model.edges.filter((e) => e[0] !== n && e[2] !== n);
    });
  el("connect").onclick = () => {
    const a = from.value,
      b = to.value,
      l = el("label").value.trim();
    if (/[<>@!]/.test(l))
      return (error.textContent = "Use a plain text label.");
    if (!a || !b || a === b)
      return (error.textContent = "Choose two different classes.");
    if (
      model.edges.some(
        (e) => [e[0], e[2]].includes(a) && [e[0], e[2]].includes(b),
      )
    )
      return (error.textContent =
        "Remove the existing connection between these classes first.");
    change(() => model.edges.push([a, el("kind").value, b, l]));
    el("label").value = "";
  };
  el("undo").onclick = () => {
    model = JSON.parse(history.pop());
    save();
    refresh();
  };
  function hide(v) {
    el("controls").hidden = v;
    el("mode").hidden = v;
    el("toggle").textContent = v ? "Show editor" : "Hide editor";
  }
  el("toggle").onclick = () => {
    hide(!el("controls").hidden);
    notifySize();
  };
  function refresh() {
    error.textContent = "";
    el("undo").disabled = !history.length;
    const { classes, edges } = model;
    for (const s of [pick, from, to]) {
      const prev = s.value;
      s.replaceChildren();
      if (s === pick) opt(s, "New class", "");
      classes.forEach(([n]) => opt(s, n, n));
      if (s !== pick && classes.some((c) => c[0] === prev)) s.value = prev;
    }
    if (to.value === from.value && classes.length > 1) to.selectedIndex = 1;
    edit();
    el("edges").replaceChildren();
    edges.forEach(([a, k, b, l], i) => {
      const r = document.createElement("div"),
        btn = document.createElement("button"),
        span = document.createElement("span");
      r.className = "viz-row text-small";
      span.style.overflowWrap = "anywhere";
      span.textContent = a + " " + k + " " + b + (l ? " · " + l : "");
      btn.className = "btn btn-ghost";
      btn.textContent = "Remove";
      btn.onclick = () => change(() => edges.splice(i, 1));
      r.append(span, btn);
      el("edges").append(r);
    });
    draw();
    notifySize();
  }
  function serialize() {
    const { classes, edges } = model;
    return [
      "@startuml",
      ...classes.flatMap(([n, m]) => [
        "class " + n + " {",
        ...m.map((v) => "  " + v),
        "}",
      ]),
      ...edges.map(
        ([a, k, b, l]) => a + " " + k + " " + b + (l ? " : " + l : ""),
      ),
      "@enduml",
    ].join(nl);
  }
  function draw() {
    if (!model || root.hidden) return;
    const { classes, edges } = model,
      W = Math.max(276, board.clientWidth);
    function color(v) {
      const t = document.createElement("span");
      t.style.color = v;
      root.append(t);
      const c = getComputedStyle(t).color;
      t.remove();
      return c;
    }
    const ink = color("var(--foreground)"),
      bg = color("var(--background)"),
      line = color(
        "color-mix(in srgb,var(--viz-series-2) 65%,var(--foreground))",
      ),
      accent = color(
        "color-mix(in srgb,var(--viz-series-1) 70%,var(--foreground))",
      ),
      fill = color(
        "color-mix(in srgb,var(--viz-series-1) 13%,var(--background))",
      );
    const ns = "http://www.w3.org/2000/svg";
    svg = document.createElementNS(ns, "svg");
    function shape(tag, attrs, txt) {
      const n = document.createElementNS(ns, tag);
      for (const k in attrs) n.setAttribute(k, attrs[k]);
      if (txt) n.textContent = txt;
      svg.append(n);
      return n;
    }
    const text = (x, y, t, size = 13, anchor = "middle") =>
      shape(
        "text",
        {
          x,
          y,
          fill: ink,
          "font-size": size,
          "font-family": "system-ui",
          "text-anchor": anchor,
        },
        t,
      );
    const idx = (n) => classes.findIndex((c) => c[0] === n);
    const side = edges.filter(([a, k, b]) => Math.abs(idx(a) - idx(b)) > 1);
    const w = Math.min(
        288,
        W - 24 - (side.length ? Math.min(100, side.length * 17 + 24) : 0),
      ),
      x = (W - w) / 2 - (side.length ? (W - w) / 2 - 10 : 0),
      mid = x + w / 2;
    let y = 6;
    const nodes = classes.map(([n, m]) => {
      const lines = m.flatMap(
        (v) =>
          v.match(new RegExp(".{1," + Math.floor((w - 24) / 8) + "}", "gu")) ||
          [],
      );
      const h = 44 + Math.max(1, lines.length) * 19,
        p = { n, lines, y, h };
      y += h + 44;
      return p;
    });
    const H = Math.max(76, y - 38 + side.length * 22);
    svg.setAttribute("width", W);
    svg.setAttribute("height", H);
    svg.setAttribute("role", "img");
    svg.setAttribute("aria-label", src.value);
    shape("rect", { width: W, height: H, fill: bg });
    if (!nodes.length) text(W / 2, 40, "Add a class to begin");
    for (const p of nodes) {
      shape("rect", {
        x,
        y: p.y,
        width: w,
        height: p.h,
        fill: bg,
        stroke: accent,
        rx: 5,
      });
      shape("rect", {
        x: x + 1,
        y: p.y + 1,
        width: w - 2,
        height: 31,
        fill,
        rx: 4,
      });
      shape("path", {
        d: "M" + x + " " + (p.y + 32) + "h" + w,
        stroke: accent,
      });
      const title = text(mid, p.y + 21, p.n, 14);
      title.setAttribute("font-weight", 600);
      if (p.n.length * 10 > w - 16) {
        title.setAttribute("textLength", w - 16);
        title.setAttribute("lengthAdjust", "spacingAndGlyphs");
      }
      p.lines.forEach((l, i) =>
        text(x + 12, p.y + 51 + 19 * i, l, 12, "start").setAttribute(
          "font-family",
          "monospace",
        ),
      );
    }
    edges.forEach((e) => {
      const [a, k, b, l] = e,
        A = nodes[idx(a)],
        B = nodes[idx(b)],
        j = side.indexOf(e),
        d = A.y < B.y ? 1 : -1;

      let sx = mid,
        sy = d > 0 ? A.y + A.h : A.y,
        tx = mid,
        ty = d > 0 ? B.y : B.y + B.h,
        path = "M" + sx + " " + sy + "V" + ty,
        ra = d * 90,
        rb = ra;
      if (j >= 0) {
        sx = tx = x + w;
        sy = A.y + A.h / 2;
        ty = B.y + B.h / 2;
        const lane = sx + 18 + ((j + 1) * (W - sx - 26)) / side.length;
        path = "M" + sx + " " + sy + "H" + lane + "V" + ty + "H" + tx;
        ra = 0;
        rb = 180;
        text(
          W / 2,
          H - 10 - 22 * j,
          j + 1 + ". " + a + " " + k + " " + b + (l ? " · " + l : ""),
          12,
        ).setAttribute(
          "textLength",
          Math.min(W - 20, (a.length + b.length + l.length + 10) * 7),
        );
        text(lane - 9, (sy + ty) / 2 + 4, String(j + 1), 11);
      }
      shape("path", {
        d: path,
        stroke: line,
        fill: "none",
        "stroke-width": 1.6,
        "stroke-dasharray": k.startsWith(".") ? "5 4" : "none",
      });
      const diamond = k === "*--" || k === "o--",
        tri = k.endsWith("|>");
      shape("path", {
        transform:
          "translate(" +
          (diamond ? sx : tx) +
          " " +
          (diamond ? sy : ty) +
          ") rotate(" +
          (diamond ? ra : rb) +
          ")",
        d: diamond
          ? "M0 0L9 -5L18 0L9 5Z"
          : tri
            ? "M0 0L-13 -7L-13 7Z"
            : "M-10 -5L0 0L-10 5",
        fill: diamond && k === "*--" ? line : diamond || tri ? bg : "none",
        stroke: line,
        "stroke-width": 1.6,
      });
      if (j < 0 && l) {
        const t = text(mid + 10, (sy + ty) / 2 + 4, l, 12, "start");
        if (l.length * 8 > W - mid - 15) {
          t.setAttribute("textLength", W - mid - 15);
          t.setAttribute("lengthAdjust", "spacingAndGlyphs");
        }
      }
    });
    board.replaceChildren(svg);
  }
  function pdf(canvas) {
    const bytes = atob(canvas.toDataURL("image/jpeg", 0.96).split(",")[1]),
      w = canvas.width / 2,
      h = canvas.height / 2;
    const stream = "q " + w + " 0 0 " + h + " 0 0 cm /Im Do Q";
    const objs = [
      "<< /Type /Catalog /Pages 2 0 R >>",
      "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
      "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 " +
        w +
        " " +
        h +
        "] /Resources << /XObject << /Im 4 0 R >> >> /Contents 5 0 R >>",
      "<< /Type /XObject /Subtype /Image /Width " +
        canvas.width +
        " /Height " +
        canvas.height +
        " /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length " +
        bytes.length +
        " >>" +
        nl +
        "stream" +
        nl +
        bytes +
        nl +
        "endstream",
      "<< /Length " +
        stream.length +
        " >>" +
        nl +
        "stream" +
        nl +
        stream +
        nl +
        "endstream",
    ];
    let s = "%PDF-1.4" + nl,
      table = "0000000000 65535 f " + nl;
    objs.forEach((o, i) => {
      table += String(s.length).padStart(10, "0") + " 00000 n " + nl;
      s += i + 1 + " 0 obj" + nl + o + nl + "endobj" + nl;
    });
    s +=
      "xref" +
      nl +
      "0 6" +
      nl +
      table +
      "trailer << /Size 6 /Root 1 0 R >>" +
      nl +
      "startxref" +
      nl +
      s.length +
      nl +
      "%%EOF";
    return new Blob([Uint8Array.from(s, (c) => c.charCodeAt(0))], {
      type: "application/pdf",
    });
  }
  async function exportClass(format) {
    const f =
        format === "current" ? "svg" : format === "source" ? "puml" : format,
      xml = new XMLSerializer().serializeToString(svg),
      blob = new Blob([xml], { type: "image/svg+xml" });
    let file = blob;
    if (f === "html")
      file = new Blob(
        [
          '<!doctype html><meta charset="utf-8"><title>Class diagram</title>' +
            xml,
        ],
        { type: "text/html" },
      );
    if (f === "txt" || f === "puml")
      file = new Blob([src.value], { type: "text/plain" });
    if (f === "base64") {
      const reader = new FileReader();
      const result = await new Promise((ok, fail) => {
        reader.onload = () => ok(reader.result);
        reader.onerror = fail;
        reader.readAsDataURL(blob);
      });
      file = new Blob([result.split(",")[1]], { type: "text/plain" });
    }
    if (["png", "jpeg", "pdf"].includes(f)) {
      const img = new Image(),
        url = URL.createObjectURL(blob);
      img.src = url;
      await img.decode();
      URL.revokeObjectURL(url);
      const c = document.createElement("canvas");
      c.width = img.width * 2;
      c.height = img.height * 2;
      c.getContext("2d").drawImage(img, 0, 0, c.width, c.height);
      file =
        f === "pdf"
          ? pdf(c)
          : await new Promise((ok) => c.toBlob(ok, "image/" + f, 0.96));
    }

    const encoded = await new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(reader.result.split(",")[1]);
      reader.onerror = reject;
      reader.readAsDataURL(file);
    });
    await deliverFile(encoded, {
      filename: "classes." + f,
      mime_type: file.type,
    });
  }
  function sync() {
    const item = items[current];
    root.hidden = true;
    if (
      !item ||
      item.diagram_type !== "class" ||
      item.editable !== true ||
      item.source_omitted ||
      isFailed(item) ||
      view !== "diagram"
    )
      return false;
    if (owner !== item || lastSource !== src.value) {
      owner = null;
      model = parse(src.value);
      if (!model) return false;
      owner = item;
      lastSource = src.value;
      history = [];
      hide(false);
      mode(false);
    }
    if (!model) return false;
    root.hidden = false;
    refresh();
    return true;
  }
  new ResizeObserver(() => draw()).observe(board);
  return { sync, exportClass };
})();
