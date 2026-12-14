// FactoryPulse Mobile UI Builder — Minimalist Professional Dark UI
// Builds Page 1 ("01 · Design System") and Page 2 ("02 · Mobile App Screens" — 7 x 393x852)

(async () => {
  try {
    figma.notify("FactoryPulse: Building minimalist design system...", { timeout: 2500 });

    // -------------------------------------------------------------------------
    // 1. Helpers (Standard Figma Plugin API + dynamic-page safe)
    // -------------------------------------------------------------------------
    function hexToRgb(hex) {
      const clean = hex.replace("#", "").trim();
      const num = parseInt(clean, 16);
      return {
        r: ((num >> 16) & 255) / 255,
        g: ((num >> 8) & 255) / 255,
        b: (num & 255) / 255,
      };
    }

    function solidPaint(hex, colorVar, opacity) {
      let paint = { type: "SOLID", color: hexToRgb(hex) };
      if (typeof opacity === "number") paint.opacity = opacity;
      if (colorVar) {
        paint = figma.variables.setBoundVariableForPaint(paint, "color", colorVar);
      }
      return [paint];
    }

    function bindRadius(node, radiusVar, fallbackPx) {
      if (typeof fallbackPx === "number") node.cornerRadius = fallbackPx;
      if (radiusVar) {
        node.setBoundVariable("topLeftRadius", radiusVar);
        node.setBoundVariable("topRightRadius", radiusVar);
        node.setBoundVariable("bottomLeftRadius", radiusVar);
        node.setBoundVariable("bottomRightRadius", radiusVar);
      }
    }

    function createAutoLayout(direction, opts = {}) {
      const node = opts.asComponent ? figma.createComponent() : figma.createFrame();
      node.name = opts.name || "Frame";
      node.layoutMode = direction;
      node.primaryAxisSizingMode = opts.primaryAxisSizingMode || "AUTO";
      node.counterAxisSizingMode = opts.counterAxisSizingMode || "AUTO";
      node.primaryAxisAlignItems = opts.primaryAlign || "MIN";
      node.counterAxisAlignItems = opts.counterAlign || "MIN";
      node.itemSpacing = typeof opts.gap === "number" ? opts.gap : 0;

      const pt = opts.pt ?? opts.py ?? opts.p ?? 0;
      const pb = opts.pb ?? opts.py ?? opts.p ?? 0;
      const pl = opts.pl ?? opts.px ?? opts.p ?? 0;
      const pr = opts.pr ?? opts.px ?? opts.p ?? 0;
      node.paddingTop = pt;
      node.paddingBottom = pb;
      node.paddingLeft = pl;
      node.paddingRight = pr;

      if (opts.fillHex || opts.fillVar) {
        node.fills = solidPaint(opts.fillHex || "#111114", opts.fillVar, opts.fillOpacity);
      } else {
        node.fills = [];
      }

      if (opts.strokeHex || opts.strokeVar) {
        node.strokes = solidPaint(opts.strokeHex || "#27272A", opts.strokeVar, opts.strokeOpacity);
        node.strokeWeight = opts.strokeWeight || 1;
        node.strokeAlign = "INSIDE";
      }

      if (opts.radiusVar || typeof opts.radius === "number") {
        bindRadius(node, opts.radiusVar, opts.radius);
      }
      if (typeof opts.clipsContent === "boolean") node.clipsContent = opts.clipsContent;

      if (typeof opts.width === "number" || typeof opts.height === "number") {
        const w = typeof opts.width === "number" ? opts.width : Math.max(node.width, 100);
        const h = typeof opts.height === "number" ? opts.height : Math.max(node.height, 40);
        node.resize(w, h);
        if (direction === "VERTICAL") {
          node.counterAxisSizingMode = typeof opts.width === "number" ? "FIXED" : "AUTO";
          node.primaryAxisSizingMode = typeof opts.height === "number" ? "FIXED" : "AUTO";
        } else {
          node.primaryAxisSizingMode = typeof opts.width === "number" ? "FIXED" : "AUTO";
          node.counterAxisSizingMode = typeof opts.height === "number" ? "FIXED" : "AUTO";
        }
      }
      return node;
    }

    function appendWithSizing(parent, child, hMode, vMode) {
      parent.appendChild(child);
      if (hMode) child.layoutSizingHorizontal = hMode;
      if (vMode) child.layoutSizingVertical = vMode;
      return child;
    }

    function svgIcon(svg, w = 20, h = w, name = "Icon") {
      const node = figma.createNodeFromSvg(svg);
      node.name = name;
      node.resize(w, h);
      return node;
    }

    function addDivider(parent) {
      const line = figma.createRectangle();
      line.name = "Divider";
      line.resize(300, 1);
      line.fills = solidPaint(HEX["color/border/hairline"], C["color/border/hairline"]);
      appendWithSizing(parent, line, "FILL", "FIXED");
      return line;
    }

    // -------------------------------------------------------------------------
    // 2. Discover & Load Fonts
    // -------------------------------------------------------------------------
    const availableFonts = await figma.listAvailableFontsAsync();
    function resolveFont(preferredFamilies, desiredStyle) {
      for (const fam of preferredFamilies) {
        const styles = availableFonts
          .filter((f) => f.fontName.family === fam)
          .map((f) => f.fontName.style);
        if (styles.length > 0) {
          if (styles.includes(desiredStyle)) return { family: fam, style: desiredStyle };
          if (desiredStyle === "Semi Bold" && styles.includes("SemiBold")) {
            return { family: fam, style: "SemiBold" };
          }
          if (styles.includes("Regular")) return { family: fam, style: "Regular" };
          return { family: fam, style: styles[0] };
        }
      }
      return { family: "Inter", style: "Regular" };
    }

    const FONT_REG = resolveFont(["Inter", "SF Pro Text", "Roboto"], "Regular");
    const FONT_MED = resolveFont(["Inter", "SF Pro Text", "Roboto"], "Medium");
    const FONT_SEMI = resolveFont(["Inter", "SF Pro Text", "Roboto"], "Semi Bold");
    const FONT_MONO = resolveFont(["JetBrains Mono", "Roboto Mono", "Inter"], "Medium");

    const uniqueFonts = [];
    const seenFontKeys = new Set();
    for (const f of [FONT_REG, FONT_MED, FONT_SEMI, FONT_MONO]) {
      const key = `${f.family}::${f.style}`;
      if (!seenFontKeys.has(key)) {
        seenFontKeys.add(key);
        uniqueFonts.push(f);
      }
    }
    await Promise.all(uniqueFonts.map((f) => figma.loadFontAsync(f)));

    // -------------------------------------------------------------------------
    // 3. Variables & Text Styles (Minimalist Zinc + Sky Palette)
    // -------------------------------------------------------------------------
    const existingCollections = [...(await figma.variables.getLocalVariableCollectionsAsync())];
    const existingVars = [...(await figma.variables.getLocalVariablesAsync())];

    function ensureCollection(name, defaultModeName) {
      let col = existingCollections.find((c) => c.name === name);
      if (!col) {
        col = figma.variables.createVariableCollection(name);
        if (defaultModeName && col.modes[0]) {
          col.renameMode(col.modes[0].modeId, defaultModeName);
        }
        existingCollections.push(col);
      }
      return col;
    }

    function upsertVariable(collection, name, resolvedType, value, scopes, codeSyntax) {
      let v = existingVars.find(
        (item) => item.name === name && item.variableCollectionId === collection.id
      );
      if (!v) {
        v = figma.variables.createVariable(name, collection, resolvedType);
        existingVars.push(v);
      }
      v.setValueForMode(collection.modes[0].modeId, value);
      if (Array.isArray(scopes)) v.scopes = scopes;
      if (codeSyntax) {
        if (codeSyntax.WEB) v.setVariableCodeSyntax("WEB", codeSyntax.WEB);
        if (codeSyntax.iOS) v.setVariableCodeSyntax("iOS", codeSyntax.iOS);
        if (codeSyntax.ANDROID) v.setVariableCodeSyntax("ANDROID", codeSyntax.ANDROID);
      }
      return v;
    }

    const primCol = ensureCollection("Primitives", "Value");
    const colorCol = ensureCollection("Color", "Dark");
    const spacingCol = ensureCollection("Spacing", "Value");
    const radiusCol = ensureCollection("Radius", "Value");

    const PRIMITIVE_HEX = {
      "zinc/950": "#09090B",
      "zinc/925": "#111114",
      "zinc/900": "#18181B",
      "zinc/800": "#27272A",
      "zinc/500": "#71717A",
      "zinc/400": "#A1A1AA",
      "zinc/50": "#FAFAFA",
      "sky/500": "#0EA5E9",
      "sky/400": "#38BDF8",
      "green/500": "#22C55E",
      "amber/500": "#F59E0B",
      "red/500": "#EF4444",
    };

    const P = {};
    for (const [k, hex] of Object.entries(PRIMITIVE_HEX)) {
      P[k] = upsertVariable(primCol, k, "COLOR", hexToRgb(hex), []);
    }

    const SEMANTIC_COLORS = [
      ["color/bg/canvas", "zinc/950", ["FRAME_FILL", "SHAPE_FILL"], "--fp-bg-canvas"],
      ["color/bg/surface", "zinc/925", ["FRAME_FILL", "SHAPE_FILL"], "--fp-bg-surface"],
      ["color/bg/subtle", "zinc/900", ["FRAME_FILL", "SHAPE_FILL"], "--fp-bg-subtle"],
      ["color/border/hairline", "zinc/800", ["STROKE_COLOR", "SHAPE_FILL"], "--fp-border-hairline"],
      ["color/text/primary", "zinc/50", ["TEXT_FILL"], "--fp-text-primary"],
      ["color/text/secondary", "zinc/400", ["TEXT_FILL"], "--fp-text-secondary"],
      ["color/text/muted", "zinc/500", ["TEXT_FILL"], "--fp-text-muted"],
      ["color/text/inverse", "zinc/950", ["TEXT_FILL"], "--fp-text-inverse"],
      ["color/accent/primary", "sky/500", ["FRAME_FILL", "SHAPE_FILL", "TEXT_FILL", "STROKE_COLOR"], "--fp-accent-primary"],
      ["color/accent/soft", "sky/400", ["TEXT_FILL", "STROKE_COLOR"], "--fp-accent-soft"],
      ["color/status/healthy", "green/500", ["SHAPE_FILL", "TEXT_FILL"], "--fp-status-healthy"],
      ["color/status/warning", "amber/500", ["SHAPE_FILL", "TEXT_FILL"], "--fp-status-warning"],
      ["color/status/critical", "red/500", ["SHAPE_FILL", "TEXT_FILL"], "--fp-status-critical"],
      ["color/status/offline", "zinc/500", ["SHAPE_FILL", "TEXT_FILL"], "--fp-status-offline"],
    ];

    const C = {};
    const HEX = {};
    for (const [name, primKey, scopes, cssVar] of SEMANTIC_COLORS) {
      const nativeName = name.replace(/\//g, "_");
      C[name] = upsertVariable(
        colorCol,
        name,
        "COLOR",
        { type: "VARIABLE_ALIAS", id: P[primKey].id },
        scopes,
        { WEB: `var(${cssVar})`, iOS: nativeName, ANDROID: nativeName }
      );
      HEX[name] = PRIMITIVE_HEX[primKey];
    }

    const S = {};
    for (const [name, val] of [
      ["spacing/xs", 4],
      ["spacing/sm", 8],
      ["spacing/md", 12],
      ["spacing/lg", 16],
      ["spacing/xl", 24],
    ]) {
      S[name] = upsertVariable(spacingCol, name, "FLOAT", val, ["GAP"], {
        WEB: `var(--fp-${name.replace("/", "-")})`,
      });
    }

    const R = {};
    for (const [name, val] of [
      ["radius/sm", 8],
      ["radius/md", 12],
      ["radius/lg", 16],
      ["radius/full", 999],
    ]) {
      R[name] = upsertVariable(radiusCol, name, "FLOAT", val, ["CORNER_RADIUS"], {
        WEB: `var(--fp-${name.replace("/", "-")})`,
      });
    }

    // Text Styles (7 restrained roles)
    const existingTextStyles = [...(await figma.getLocalTextStylesAsync())];
    function upsertTextStyle(name, fontName, fontSize, lineHeightPx, letterSpacingPct = 0) {
      let style = existingTextStyles.find((ts) => ts.name === name);
      if (!style) {
        style = figma.createTextStyle();
        style.name = name;
        existingTextStyles.push(style);
      }
      style.fontName = fontName;
      style.fontSize = fontSize;
      style.lineHeight = { unit: "PIXELS", value: lineHeightPx };
      if (letterSpacingPct !== 0) {
        style.letterSpacing = { unit: "PERCENT", value: letterSpacingPct };
      }
      return style;
    }

    const TS = {
      "Heading/24": upsertTextStyle("Heading/24", FONT_SEMI, 24, 30, -2),
      "Title/17": upsertTextStyle("Title/17", FONT_SEMI, 17, 22, -1),
      "Subtitle/15": upsertTextStyle("Subtitle/15", FONT_MED, 15, 20),
      "Body/14": upsertTextStyle("Body/14", FONT_REG, 14, 20),
      "Caption/12": upsertTextStyle("Caption/12", FONT_REG, 12, 16),
      "Metric/28": upsertTextStyle("Metric/28", FONT_SEMI, 28, 32, -2),
      "Metric/18": upsertTextStyle("Metric/18", FONT_MED, 18, 22, -1),
    };

    const pendingAsyncOps = [];

    function addText(parent, text, opts = {}) {
      const t = figma.createText();
      t.name = opts.name || "Text";
      const styleObj = opts.style ? TS[opts.style] : TS["Body/14"];
      t.fontName = opts.fontName || styleObj.fontName;
      if (opts.style && TS[opts.style]) {
        t.fontSize = styleObj.fontSize;
        if (styleObj.lineHeight) t.lineHeight = styleObj.lineHeight;
        if (styleObj.letterSpacing) t.letterSpacing = styleObj.letterSpacing;
        if (typeof t.setTextStyleIdAsync === "function") {
          pendingAsyncOps.push(t.setTextStyleIdAsync(styleObj.id));
        }
      } else {
        t.fontSize = opts.fontSize || 14;
      }
      t.characters = String(text);
      const colorToken = opts.colorToken || "color/text/primary";
      t.fills = solidPaint(HEX[colorToken] || opts.colorHex || "#FAFAFA", C[colorToken]);

      if (opts.align) t.textAlignHorizontal = opts.align;
      if (opts.wrap) {
        t.textAutoResize = "HEIGHT";
        t.resize(opts.width || 240, 20);
      } else {
        t.textAutoResize = "WIDTH_AND_HEIGHT";
      }

      if (parent) {
        parent.appendChild(t);
        if (opts.fillWidth) t.layoutSizingHorizontal = "FILL";
      }
      return t;
    }

    function setInstanceText(instance, targetName, newText, colorToken) {
      const node = instance.findAll((n) => n.type === "TEXT" && n.name === targetName)[0];
      if (!node) return;
      node.characters = String(newText);
      if (colorToken && C[colorToken]) {
        node.fills = solidPaint(HEX[colorToken], C[colorToken]);
      }
    }

    // -------------------------------------------------------------------------
    // 4. Prepare Pages (dynamic-page safe)
    // -------------------------------------------------------------------------
    async function ensureCleanPage(name, reuseFirst = false) {
      let page = figma.root.children.find((p) => p.name === name);
      if (!page && reuseFirst && figma.root.children.length > 0 && figma.root.children[0].name === "Page 1") {
        page = figma.root.children[0];
        page.name = name;
      }
      if (!page) {
        page = figma.createPage();
        page.name = name;
      }
      if (typeof page.loadAsync === "function") await page.loadAsync();
      page.backgrounds = solidPaint("#060608");
      return page;
    }

    const dsPage = await ensureCleanPage("01 · Design System", true);
    const screensPage = await ensureCleanPage("02 · Mobile App Screens", false);

    for (const ch of [...screensPage.children]) ch.remove();
    for (const ch of [...dsPage.children]) ch.remove();

    // =========================================================================
    // PAGE 1: 01 · DESIGN SYSTEM (Minimalist & Clean)
    // =========================================================================
    await figma.setCurrentPageAsync(dsPage);

    const dsBoard = createAutoLayout("VERTICAL", {
      name: "FactoryPulse — Minimal Design System",
      gap: 32,
      p: 48,
      fillHex: HEX["color/bg/canvas"],
      fillVar: C["color/bg/canvas"],
      strokeHex: HEX["color/border/hairline"],
      strokeVar: C["color/border/hairline"],
      radius: 20,
    });
    dsPage.appendChild(dsBoard);
    dsBoard.x = 0;
    dsBoard.y = 0;

    // Header
    const dsHeader = createAutoLayout("VERTICAL", { name: "Header", gap: 6 });
    appendWithSizing(dsBoard, dsHeader, "FILL", "HUG");
    addText(dsHeader, "FactoryPulse Design System", {
      style: "Heading/24",
      colorToken: "color/text/primary",
    });
    addText(
      dsHeader,
      "Zinc Dark Neutrals · Single Sky Accent (#0EA5E9) · Hairline Dividers · 6 Core Components",
      { style: "Body/14", colorToken: "color/text/secondary" }
    );

    // 1. Color Swatches (Clean compact row)
    const colorPanel = createAutoLayout("VERTICAL", {
      name: "Tokens · Colors",
      gap: 16,
      p: 24,
      fillHex: HEX["color/bg/surface"],
      fillVar: C["color/bg/surface"],
      strokeHex: HEX["color/border/hairline"],
      strokeVar: C["color/border/hairline"],
      radius: 16,
    });
    appendWithSizing(dsBoard, colorPanel, "FILL", "HUG");
    addText(colorPanel, "Color Palette", { style: "Title/17", colorToken: "color/text/primary" });

    const swRow = createAutoLayout("HORIZONTAL", { name: "Swatches", gap: 14 });
    colorPanel.appendChild(swRow);
    for (const [label, tok] of [
      ["Canvas", "color/bg/canvas"],
      ["Surface", "color/bg/surface"],
      ["Subtle", "color/bg/subtle"],
      ["Accent", "color/accent/primary"],
      ["Healthy", "color/status/healthy"],
      ["Warning", "color/status/warning"],
      ["Critical", "color/status/critical"],
    ]) {
      const item = createAutoLayout("VERTICAL", { name: label, gap: 6 });
      swRow.appendChild(item);
      const rect = figma.createRectangle();
      rect.resize(96, 40);
      rect.cornerRadius = 10;
      rect.fills = solidPaint(HEX[tok], C[tok]);
      rect.strokes = solidPaint(HEX["color/border/hairline"], C["color/border/hairline"]);
      rect.strokeWeight = 1;
      item.appendChild(rect);
      addText(item, label, { style: "Caption/12", colorToken: "color/text/primary" });
      addText(item, HEX[tok], { style: "Caption/12", colorToken: "color/text/muted" });
    }

    // 2. Typography Ramp
    const typePanel = createAutoLayout("VERTICAL", {
      name: "Tokens · Typography",
      gap: 12,
      p: 24,
      fillHex: HEX["color/bg/surface"],
      fillVar: C["color/bg/surface"],
      strokeHex: HEX["color/border/hairline"],
      strokeVar: C["color/border/hairline"],
      radius: 16,
    });
    appendWithSizing(dsBoard, typePanel, "FILL", "HUG");
    addText(typePanel, "Typography", { style: "Title/17", colorToken: "color/text/primary" });
    for (const [styleName, sample] of [
      ["Heading/24", "Detroit Plant #1"],
      ["Title/17", "CNC-Mill-04 Diagnostics"],
      ["Subtitle/15", "Spindle Bearing Vibration"],
      ["Body/14", "Vibration RMS exceeded 7.5 mm/s threshold."],
      ["Caption/12", "Line B · Updated 2s ago"],
      ["Metric/28", "86%   ·   14.5h RUL"],
    ]) {
      const r = createAutoLayout("HORIZONTAL", { name: styleName, gap: 16, counterAlign: "CENTER" });
      typePanel.appendChild(r);
      const tag = addText(r, styleName, {
        style: "Caption/12",
        colorToken: "color/text/muted",
        wrap: true,
        width: 110,
      });
      tag.layoutSizingHorizontal = "FIXED";
      addText(r, sample, { style: styleName, colorToken: "color/text/primary" });
    }

    // 3. Core Components (6 minimal components)
    const compPanel = createAutoLayout("VERTICAL", {
      name: "Components",
      gap: 20,
      p: 24,
      fillHex: HEX["color/bg/surface"],
      fillVar: C["color/bg/surface"],
      strokeHex: HEX["color/border/hairline"],
      strokeVar: C["color/border/hairline"],
      radius: 16,
    });
    appendWithSizing(dsBoard, compPanel, "FILL", "HUG");
    addText(compPanel, "Core Components", { style: "Title/17", colorToken: "color/text/primary" });

    // 3.1 StatusDot (Healthy / Warning / Critical / Offline)
    const dotGroup = createAutoLayout("VERTICAL", { gap: 8 });
    compPanel.appendChild(dotGroup);
    addText(dotGroup, "StatusDot", { style: "Caption/12", colorToken: "color/text/secondary" });
    const dotVars = [];
    for (const [state, tok] of [
      ["Healthy", "color/status/healthy"],
      ["Warning", "color/status/warning"],
      ["Critical", "color/status/critical"],
      ["Offline", "color/status/offline"],
    ]) {
      const c = createAutoLayout("HORIZONTAL", {
        asComponent: true,
        name: `State=${state}`,
        width: 12,
        height: 12,
        primaryAlign: "CENTER",
        counterAlign: "CENTER",
      });
      const el = figma.createEllipse();
      el.name = "Dot";
      el.resize(8, 8);
      el.fills = solidPaint(HEX[tok], C[tok]);
      c.appendChild(el);
      dotGroup.appendChild(c);
      dotVars.push(c);
    }
    const StatusDotSet = figma.combineAsVariants(dotVars, dotGroup);
    StatusDotSet.name = "StatusDot";
    StatusDotSet.layoutMode = "HORIZONTAL";
    StatusDotSet.itemSpacing = 12;
    StatusDotSet.paddingTop = 8;
    StatusDotSet.paddingBottom = 8;
    StatusDotSet.paddingLeft = 8;
    StatusDotSet.paddingRight = 8;
    StatusDotSet.primaryAxisSizingMode = "AUTO";
    StatusDotSet.counterAxisSizingMode = "AUTO";
    StatusDotSet.fills = [];

    // 3.2 Button (Primary / Secondary)
    const btnGroup = createAutoLayout("VERTICAL", { gap: 8 });
    compPanel.appendChild(btnGroup);
    addText(btnGroup, "Button", { style: "Caption/12", colorToken: "color/text/secondary" });
    const btnVars = [];
    for (const [styleName, bgTok, textTok, borderTok] of [
      ["Primary", "color/accent/primary", "color/text/inverse", null],
      ["Secondary", "color/bg/subtle", "color/text/primary", "color/border/hairline"],
    ]) {
      const c = createAutoLayout("HORIZONTAL", {
        asComponent: true,
        name: `Style=${styleName}`,
        height: 46,
        px: 18,
        fillHex: HEX[bgTok],
        fillVar: C[bgTok],
        strokeHex: borderTok ? HEX[borderTok] : null,
        strokeVar: borderTok ? C[borderTok] : null,
        radiusVar: R["radius/md"],
        radius: 12,
        primaryAlign: "CENTER",
        counterAlign: "CENTER",
      });
      addText(c, `${styleName} Action`, { name: "Label", style: "Subtitle/15", colorToken: textTok });
      btnGroup.appendChild(c);
      btnVars.push(c);
    }
    const ButtonSet = figma.combineAsVariants(btnVars, btnGroup);
    ButtonSet.name = "Button";
    ButtonSet.layoutMode = "HORIZONTAL";
    ButtonSet.itemSpacing = 12;
    ButtonSet.paddingTop = 8;
    ButtonSet.paddingBottom = 8;
    ButtonSet.paddingLeft = 8;
    ButtonSet.paddingRight = 8;
    ButtonSet.primaryAxisSizingMode = "AUTO";
    ButtonSet.counterAxisSizingMode = "AUTO";
    ButtonSet.fills = [];

    // 3.3 TextInput + ListRow
    const rowCompWrap = createAutoLayout("HORIZONTAL", { gap: 20 });
    compPanel.appendChild(rowCompWrap);

    const TextInputComp = createAutoLayout("VERTICAL", {
      asComponent: true,
      name: "TextInput",
      gap: 6,
      width: 345,
    });
    rowCompWrap.appendChild(TextInputComp);
    addText(TextInputComp, "Email", { name: "FieldLabel", style: "Caption/12", colorToken: "color/text/secondary" });
    const inBox = createAutoLayout("HORIZONTAL", {
      name: "InputBox",
      height: 46,
      px: 14,
      fillHex: HEX["color/bg/subtle"],
      fillVar: C["color/bg/subtle"],
      strokeHex: HEX["color/border/hairline"],
      strokeVar: C["color/border/hairline"],
      radiusVar: R["radius/md"],
      radius: 12,
      counterAlign: "CENTER",
    });
    appendWithSizing(TextInputComp, inBox, "FILL", "FIXED");
    addText(inBox, "engineer@factorypulse.io", { name: "InputValue", style: "Body/14", colorToken: "color/text/primary" });

    const ListRowComp = createAutoLayout("HORIZONTAL", {
      asComponent: true,
      name: "ListRow",
      gap: 12,
      px: 16,
      py: 14,
      width: 345,
      primaryAlign: "SPACE_BETWEEN",
      counterAlign: "CENTER",
    });
    rowCompWrap.appendChild(ListRowComp);
    const lrLeft = createAutoLayout("HORIZONTAL", { name: "Left", gap: 12, counterAlign: "CENTER" });
    appendWithSizing(ListRowComp, lrLeft, "FILL", "HUG");
    const lrDot = StatusDotSet.children.find((c) => c.name === "State=Critical").createInstance();
    lrDot.name = "StatusDot";
    lrLeft.appendChild(lrDot);
    const lrTxt = createAutoLayout("VERTICAL", { name: "TextCol", gap: 2 });
    appendWithSizing(lrLeft, lrTxt, "FILL", "HUG");
    addText(lrTxt, "CNC-Mill-04", { name: "RowTitle", style: "Subtitle/15", colorToken: "color/text/primary" });
    addText(lrTxt, "Line B · RUL 14.5h", { name: "RowSub", style: "Caption/12", colorToken: "color/text/secondary" });

    const lrRight = createAutoLayout("HORIZONTAL", { name: "Right", gap: 8, counterAlign: "CENTER" });
    ListRowComp.appendChild(lrRight);
    addText(lrRight, "42%", { name: "RowValue", style: "Subtitle/15", colorToken: "color/text/primary" });
    lrRight.appendChild(
      svgIcon(
        `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg"><path d="M9 18l6-6-6-6" stroke="#71717A" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>`,
        16,
        16,
        "Chevron"
      )
    );

    // 3.4 BottomNavBar (4 spacious tabs)
    const BottomNavComp = createAutoLayout("HORIZONTAL", {
      asComponent: true,
      name: "BottomNavBar",
      width: 393,
      height: 74,
      px: 20,
      pt: 10,
      pb: 18,
      fillHex: HEX["color/bg/surface"],
      fillVar: C["color/bg/surface"],
      strokeHex: HEX["color/border/hairline"],
      strokeVar: C["color/border/hairline"],
      primaryAlign: "SPACE_BETWEEN",
      counterAlign: "CENTER",
    });
    compPanel.appendChild(BottomNavComp);

    const NAV_TABS = [
      [
        "Home",
        `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg"><path d="M3 10.5L12 3l9 7.5V20a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1v-9.5z" stroke="#38BDF8" stroke-width="1.8" stroke-linejoin="round"/></svg>`,
        true,
      ],
      [
        "Machines",
        `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg"><rect x="4" y="4" width="16" height="16" rx="3" stroke="#71717A" stroke-width="1.8"/><circle cx="12" cy="12" r="3" stroke="#71717A" stroke-width="1.8"/></svg>`,
        false,
      ],
      [
        "Alerts",
        `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg"><path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9" stroke="#71717A" stroke-width="1.8" stroke-linecap="round"/><path d="M13.73 21a2 2 0 0 1-3.46 0" stroke="#71717A" stroke-width="1.8" stroke-linecap="round"/></svg>`,
        false,
      ],
      [
        "Orders",
        `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg"><path d="M9 5H7a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V7a2 2 0 0 0-2-2h-2" stroke="#71717A" stroke-width="1.8"/><rect x="9" y="3" width="6" height="4" rx="1" stroke="#71717A" stroke-width="1.8"/></svg>`,
        false,
      ],
    ];

    for (const [tabName, iconStr, isActive] of NAV_TABS) {
      const tab = createAutoLayout("VERTICAL", {
        name: `Tab/${tabName}`,
        gap: 4,
        width: 76,
        primaryAlign: "CENTER",
        counterAlign: "CENTER",
      });
      BottomNavComp.appendChild(tab);
      tab.appendChild(svgIcon(iconStr, 20, 20, `Icon/${tabName}`));
      addText(tab, tabName, {
        name: "TabLabel",
        style: "Caption/12",
        colorToken: isActive ? "color/accent/soft" : "color/text/muted",
      });
    }

    await Promise.all(pendingAsyncOps.splice(0, pendingAsyncOps.length));

    // =========================================================================
    // PAGE 2: 02 · MOBILE APP SCREENS (7 Clean Minimalist Screens, 1 Row)
    // =========================================================================
    await figma.setCurrentPageAsync(screensPage);
    figma.notify("FactoryPulse: Building 7 minimalist mobile screens...", { timeout: 2500 });

    const flowHeading = addText(null, "FACTORYPULSE MOBILE · MINIMALIST DARK UI (393×852)", {
      name: "FlowHeading",
      style: "Title/17",
      colorToken: "color/text/secondary",
    });
    screensPage.appendChild(flowHeading);
    flowHeading.x = 0;
    flowHeading.y = 20;

    const screenFrames = [];

    function createScreen(title, idx) {
      const screen = createAutoLayout("VERTICAL", {
        name: title,
        width: 393,
        height: 852,
        fillHex: HEX["color/bg/canvas"],
        fillVar: C["color/bg/canvas"],
        strokeHex: HEX["color/border/hairline"],
        strokeVar: C["color/border/hairline"],
        radius: 40,
        clipsContent: true,
      });
      screensPage.appendChild(screen);
      screen.x = idx * 457;
      screen.y = 68;
      screenFrames.push(screen);

      // Minimal iOS Status Bar
      const status = createAutoLayout("HORIZONTAL", {
        name: "StatusBar",
        height: 48,
        px: 26,
        pt: 14,
        pb: 8,
        primaryAlign: "SPACE_BETWEEN",
        counterAlign: "CENTER",
      });
      appendWithSizing(screen, status, "FILL", "FIXED");
      addText(status, "9:41", { style: "Subtitle/15", colorToken: "color/text/primary" });
      status.appendChild(
        svgIcon(
          `<svg width="58" height="12" viewBox="0 0 58 12" fill="none" xmlns="http://www.w3.org/2000/svg">
            <rect x="0" y="7" width="3" height="4" rx="1" fill="#FAFAFA"/>
            <rect x="5" y="5" width="3" height="6" rx="1" fill="#FAFAFA"/>
            <rect x="10" y="3" width="3" height="8" rx="1" fill="#FAFAFA"/>
            <rect x="15" y="1" width="3" height="10" rx="1" fill="#FAFAFA"/>
            <rect x="34" y="1" width="20" height="10" rx="2.5" stroke="#71717A" stroke-width="1.2"/>
            <rect x="36" y="3" width="15" height="6" rx="1" fill="#FAFAFA"/>
          </svg>`,
          58,
          12,
          "StatusIcons"
        )
      );

      const body = createAutoLayout("VERTICAL", {
        name: "Content",
        gap: 20,
        px: 24,
        pt: 8,
        pb: 20,
      });
      appendWithSizing(screen, body, "FILL", "FILL");
      return { screen, body };
    }

    function addBottomNav(screen, activeTab) {
      const nav = BottomNavComp.createInstance();
      nav.name = "BottomNavBar";
      appendWithSizing(screen, nav, "FILL", "FIXED");
      for (const [tabName] of NAV_TABS) {
        const tabFrame = nav.findOne((n) => n.name === `Tab/${tabName}`);
        if (!tabFrame) continue;
        const isAct = tabName === activeTab;
        const lbl = tabFrame.findOne((n) => n.type === "TEXT");
        if (lbl) {
          lbl.fills = solidPaint(
            isAct ? HEX["color/accent/soft"] : HEX["color/text/muted"],
            isAct ? C["color/accent/soft"] : C["color/text/muted"]
          );
        }
        for (const v of tabFrame.findAll((n) => n.type === "VECTOR")) {
          if (Array.isArray(v.strokes) && v.strokes.length > 0) {
            v.strokes = solidPaint(
              isAct ? HEX["color/accent/soft"] : HEX["color/text/muted"],
              isAct ? C["color/accent/soft"] : C["color/text/muted"]
            );
          }
        }
      }
      return nav;
    }

    function addHomeBar(screen) {
      const wrap = createAutoLayout("HORIZONTAL", {
        name: "HomeIndicator",
        height: 24,
        primaryAlign: "CENTER",
        counterAlign: "CENTER",
      });
      appendWithSizing(screen, wrap, "FILL", "FIXED");
      const bar = figma.createRectangle();
      bar.resize(130, 4);
      bar.cornerRadius = 999;
      bar.fills = solidPaint("#27272A");
      wrap.appendChild(bar);
    }

    function makeGroupedCard(parent, rowsData) {
      const card = createAutoLayout("VERTICAL", {
        name: "GroupedList",
        fillHex: HEX["color/bg/surface"],
        fillVar: C["color/bg/surface"],
        strokeHex: HEX["color/border/hairline"],
        strokeVar: C["color/border/hairline"],
        radiusVar: R["radius/lg"],
        radius: 16,
        clipsContent: true,
      });
      appendWithSizing(parent, card, "FILL", "HUG");

      rowsData.forEach((row, idx) => {
        const inst = ListRowComp.createInstance();
        appendWithSizing(card, inst, "FILL", "HUG");
        setInstanceText(inst, "RowTitle", row.title);
        setInstanceText(inst, "RowSub", row.sub);
        setInstanceText(inst, "RowValue", row.val, row.valToken || "color/text/primary");

        const dot = inst.findOne((n) => n.name === "StatusDot");
        if (dot && dot.type === "INSTANCE" && row.state) {
          const target = StatusDotSet.children.find((c) => c.name === `State=${row.state}`);
          if (target) dot.swapComponent(target);
        }
        if (idx < rowsData.length - 1) {
          addDivider(card);
        }
      });
      return card;
    }

    function makeSegmented(parent, items) {
      const seg = createAutoLayout("HORIZONTAL", {
        name: "SegmentedControl",
        gap: 4,
        p: 4,
        fillHex: HEX["color/bg/surface"],
        fillVar: C["color/bg/surface"],
        strokeHex: HEX["color/border/hairline"],
        strokeVar: C["color/border/hairline"],
        radius: 12,
      });
      appendWithSizing(parent, seg, "FILL", "HUG");
      for (const [label, active] of items) {
        const pill = createAutoLayout("HORIZONTAL", {
          py: 8,
          fillHex: active ? HEX["color/bg/subtle"] : null,
          fillVar: active ? C["color/bg/subtle"] : null,
          radius: 8,
          primaryAlign: "CENTER",
          counterAlign: "CENTER",
        });
        appendWithSizing(seg, pill, "FILL", "HUG");
        addText(pill, label, {
          style: "Caption/12",
          colorToken: active ? "color/text/primary" : "color/text/secondary",
        });
      }
      return seg;
    }

    function addBackNav(body, title, rightLabel) {
      const hdr = createAutoLayout("HORIZONTAL", {
        name: "BackNav",
        primaryAlign: "SPACE_BETWEEN",
        counterAlign: "CENTER",
      });
      appendWithSizing(body, hdr, "FILL", "HUG");
      const left = createAutoLayout("HORIZONTAL", { gap: 10, counterAlign: "CENTER" });
      hdr.appendChild(left);
      left.appendChild(
        svgIcon(
          `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg"><path d="M15 18l-6-6 6-6" stroke="#FAFAFA" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>`,
          20,
          20,
          "Back"
        )
      );
      addText(left, title, { style: "Heading/24", colorToken: "color/text/primary" });
      if (rightLabel) {
        addText(hdr, rightLabel, { style: "Caption/12", colorToken: "color/status/critical" });
      }
      return hdr;
    }

    const priBtnVar = ButtonSet.children.find((c) => c.name === "Style=Primary");

    // -------------------------------------------------------------------------
    // SCREEN 01 · Sign In
    // -------------------------------------------------------------------------
    {
      const { screen, body } = createScreen("01 · Sign In", 0);
      body.paddingTop = 72;
      body.itemSpacing = 28;

      const brand = createAutoLayout("VERTICAL", { gap: 10 });
      appendWithSizing(body, brand, "FILL", "HUG");
      brand.appendChild(
        svgIcon(
          `<svg width="44" height="44" viewBox="0 0 44 44" fill="none" xmlns="http://www.w3.org/2000/svg">
            <rect width="44" height="44" rx="12" fill="#18181B" stroke="#27272A" stroke-width="1"/>
            <path d="M10 23H16L19.5 14L24 30L27.5 19L30 23H34" stroke="#0EA5E9" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>
          </svg>`,
          44,
          44,
          "Logo"
        )
      );
      addText(brand, "Sign in to FactoryPulse", { style: "Heading/24", colorToken: "color/text/primary" });
      addText(brand, "Monitor machines, live telemetry, and maintenance orders.", {
        style: "Body/14",
        colorToken: "color/text/secondary",
        wrap: true,
        fillWidth: true,
      });

      const form = createAutoLayout("VERTICAL", { gap: 16 });
      appendWithSizing(body, form, "FILL", "HUG");

      const email = TextInputComp.createInstance();
      appendWithSizing(form, email, "FILL", "HUG");
      setInstanceText(email, "FieldLabel", "Email");
      setInstanceText(email, "InputValue", "engineer@factorypulse.io");

      const pass = TextInputComp.createInstance();
      appendWithSizing(form, pass, "FILL", "HUG");
      setInstanceText(pass, "FieldLabel", "Password");
      setInstanceText(pass, "InputValue", "••••••••••••");

      const btn = priBtnVar.createInstance();
      appendWithSizing(body, btn, "FILL", "FIXED");
      setInstanceText(btn, "Label", "Sign In");

      addHomeBar(screen);
    }

    // -------------------------------------------------------------------------
    // SCREEN 02 · Overview
    // -------------------------------------------------------------------------
    {
      const { screen, body } = createScreen("02 · Overview", 1);

      const hdr = createAutoLayout("HORIZONTAL", {
        primaryAlign: "SPACE_BETWEEN",
        counterAlign: "CENTER",
      });
      appendWithSizing(body, hdr, "FILL", "HUG");
      const hLeft = createAutoLayout("VERTICAL", { gap: 2 });
      hdr.appendChild(hLeft);
      addText(hLeft, "Detroit Plant #1", { style: "Heading/24", colorToken: "color/text/primary" });
      addText(hLeft, "Live factory telemetry", { style: "Caption/12", colorToken: "color/text/secondary" });
      const liveDot = StatusDotSet.children.find((c) => c.name === "State=Healthy").createInstance();
      hdr.appendChild(liveDot);

      // Calm Hero Health Card
      const hero = createAutoLayout("VERTICAL", {
        name: "HealthSummaryCard",
        gap: 16,
        p: 20,
        fillHex: HEX["color/bg/surface"],
        fillVar: C["color/bg/surface"],
        strokeHex: HEX["color/border/hairline"],
        strokeVar: C["color/border/hairline"],
        radius: 16,
      });
      appendWithSizing(body, hero, "FILL", "HUG");
      const heroTop = createAutoLayout("VERTICAL", { gap: 2 });
      hero.appendChild(heroTop);
      addText(heroTop, "Plant Health", { style: "Caption/12", colorToken: "color/text/secondary" });
      addText(heroTop, "86%", { style: "Metric/28", colorToken: "color/text/primary" });
      addDivider(hero);
      const statsRow = createAutoLayout("HORIZONTAL", { primaryAlign: "SPACE_BETWEEN" });
      appendWithSizing(hero, statsRow, "FILL", "HUG");
      for (const [val, lbl, tok] of [
        ["12", "Online", "color/text/primary"],
        ["2", "Open Alerts", "color/status/critical"],
        ["4", "Work Orders", "color/text/primary"],
      ]) {
        const sCol = createAutoLayout("VERTICAL", { gap: 2 });
        statsRow.appendChild(sCol);
        addText(sCol, val, { style: "Metric/18", colorToken: tok });
        addText(sCol, lbl, { style: "Caption/12", colorToken: "color/text/secondary" });
      }

      addText(body, "Needs Attention", { style: "Title/17", colorToken: "color/text/primary" });
      makeGroupedCard(body, [
        { title: "CNC-Mill-04", sub: "Line B · RUL 14.5h", val: "42%", state: "Critical", valToken: "color/status/critical" },
        { title: "Hydraulic-Press-02", sub: "Line B · RUL 58h", val: "71%", state: "Warning", valToken: "color/status/warning" },
        { title: "Conveyor-Line-A", sub: "Line A · Nominal", val: "96%", state: "Healthy", valToken: "color/text/secondary" },
      ]);

      addBottomNav(screen, "Home");
    }

    // -------------------------------------------------------------------------
    // SCREEN 03 · Machines
    // -------------------------------------------------------------------------
    {
      const { screen, body } = createScreen("03 · Machines", 2);

      const hdr = createAutoLayout("HORIZONTAL", { primaryAlign: "SPACE_BETWEEN", counterAlign: "CENTER" });
      appendWithSizing(body, hdr, "FILL", "HUG");
      addText(hdr, "Machines", { style: "Heading/24", colorToken: "color/text/primary" });
      addText(hdr, "+ Add", { style: "Subtitle/15", colorToken: "color/accent/soft" });

      const search = createAutoLayout("HORIZONTAL", {
        gap: 8,
        height: 42,
        px: 14,
        fillHex: HEX["color/bg/subtle"],
        fillVar: C["color/bg/subtle"],
        strokeHex: HEX["color/border/hairline"],
        strokeVar: C["color/border/hairline"],
        radius: 12,
        counterAlign: "CENTER",
      });
      appendWithSizing(body, search, "FILL", "FIXED");
      search.appendChild(
        svgIcon(
          `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg"><circle cx="11" cy="11" r="7" stroke="#71717A" stroke-width="1.8"/><path d="M20 20l-3.5-3.5" stroke="#71717A" stroke-width="1.8" stroke-linecap="round"/></svg>`,
          16,
          16,
          "Search"
        )
      );
      addText(search, "Search machines...", { style: "Body/14", colorToken: "color/text/muted" });

      makeSegmented(body, [
        ["All", true],
        ["Issues", false],
        ["Healthy", false],
      ]);

      makeGroupedCard(body, [
        { title: "CNC-Mill-04", sub: "Line B · 5-Axis CNC", val: "42%", state: "Critical", valToken: "color/status/critical" },
        { title: "Hydraulic-Press-02", sub: "Line B · Press", val: "71%", state: "Warning", valToken: "color/status/warning" },
        { title: "Conveyor-Line-A", sub: "Line A · Transfer", val: "96%", state: "Healthy" },
        { title: "Robotic-Welder-07", sub: "Line A · Assembly", val: "93%", state: "Healthy" },
        { title: "Packaging-Unit-01", sub: "Line A · Offline", val: "—", state: "Offline", valToken: "color/text/muted" },
      ]);

      addBottomNav(screen, "Machines");
    }

    // -------------------------------------------------------------------------
    // SCREEN 04 · Machine Detail (Live Telemetry)
    // -------------------------------------------------------------------------
    {
      const { screen, body } = createScreen("04 · Machine Detail", 3);
      body.itemSpacing = 14;
      addBackNav(body, "CNC-Mill-04", "Critical");

      // Clean AI Health Summary
      const summary = createAutoLayout("VERTICAL", {
        gap: 12,
        p: 16,
        fillHex: HEX["color/bg/surface"],
        fillVar: C["color/bg/surface"],
        strokeHex: HEX["color/border/hairline"],
        strokeVar: C["color/border/hairline"],
        radius: 16,
      });
      appendWithSizing(body, summary, "FILL", "HUG");

      const topMetrics = createAutoLayout("HORIZONTAL", { primaryAlign: "SPACE_BETWEEN" });
      appendWithSizing(summary, topMetrics, "FILL", "HUG");
      for (const [lbl, val, tok] of [
        ["Health", "42%", "color/status/critical"],
        ["Failure Risk", "87%", "color/text/primary"],
        ["Est. RUL", "14.5h", "color/accent/soft"],
      ]) {
        const c = createAutoLayout("VERTICAL", { gap: 2 });
        topMetrics.appendChild(c);
        addText(c, lbl, { style: "Caption/12", colorToken: "color/text/secondary" });
        addText(c, val, { style: "Metric/18", colorToken: tok });
      }
      addDivider(summary);
      addText(summary, "AI: Spindle vibration spike (8.4 mm/s) indicates bearing wear.", {
        style: "Body/14",
        colorToken: "color/text/secondary",
        wrap: true,
        fillWidth: true,
      });
      addDivider(summary);
      const aiActionRow = createAutoLayout("HORIZONTAL", {
        name: "AIScheduleRow",
        primaryAlign: "SPACE_BETWEEN",
        counterAlign: "CENTER",
      });
      appendWithSizing(summary, aiActionRow, "FILL", "HUG");
      addText(aiActionRow, "AI Schedule · Every 1d", {
        style: "Caption/12",
        colorToken: "color/text/muted",
      });
      addText(aiActionRow, "Analyze Now", {
        style: "Subtitle/15",
        colorToken: "color/accent/soft",
      });

      makeSegmented(body, [
        ["1H", true],
        ["24H", false],
        ["7D", false],
      ]);

      // 2x2 Minimal Sensor Tiles
      function makeTile(parent, label, value, lineHex, pathD) {
        const tile = createAutoLayout("VERTICAL", {
          gap: 10,
          p: 16,
          fillHex: HEX["color/bg/surface"],
          fillVar: C["color/bg/surface"],
          strokeHex: HEX["color/border/hairline"],
          strokeVar: C["color/border/hairline"],
          radius: 16,
        });
        appendWithSizing(parent, tile, "FILL", "HUG");
        addText(tile, label, { style: "Caption/12", colorToken: "color/text/secondary" });
        addText(tile, value, { style: "Metric/18", colorToken: "color/text/primary" });
        tile.appendChild(
          svgIcon(
            `<svg width="130" height="32" viewBox="0 0 130 32" fill="none" xmlns="http://www.w3.org/2000/svg"><path d="${pathD}" stroke="${lineHex}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>`,
            130,
            32,
            "Spark"
          )
        );
      }

      const tRow1 = createAutoLayout("HORIZONTAL", { gap: 12 });
      appendWithSizing(body, tRow1, "FILL", "HUG");
      makeTile(tRow1, "Vibration", "8.4 mm/s", "#EF4444", "M2 26L28 24L54 22L80 15L104 9L128 4");
      makeTile(tRow1, "Temperature", "84.2 °C", "#F59E0B", "M2 24L30 22L60 19L90 14L128 9");

      const tRow2 = createAutoLayout("HORIZONTAL", { gap: 12 });
      appendWithSizing(body, tRow2, "FILL", "HUG");
      makeTile(tRow2, "Current", "19.6 A", "#0EA5E9", "M2 22L32 20L64 17L96 14L128 11");
      makeTile(tRow2, "Speed", "1,420 RPM", "#22C55E", "M2 16L32 16L64 17L96 16L128 17");

      const ctaWrap = createAutoLayout("VERTICAL", { px: 24, pb: 8 });
      appendWithSizing(screen, ctaWrap, "FILL", "HUG");
      const woBtn = priBtnVar.createInstance();
      appendWithSizing(ctaWrap, woBtn, "FILL", "FIXED");
      setInstanceText(woBtn, "Label", "Create Work Order");

      addHomeBar(screen);
    }

    // -------------------------------------------------------------------------
    // SCREEN 05 · Alerts
    // -------------------------------------------------------------------------
    {
      const { screen, body } = createScreen("05 · Alerts", 4);

      const hdr = createAutoLayout("HORIZONTAL", { primaryAlign: "SPACE_BETWEEN", counterAlign: "CENTER" });
      appendWithSizing(body, hdr, "FILL", "HUG");
      addText(hdr, "Alerts", { style: "Heading/24", colorToken: "color/text/primary" });
      addText(hdr, "3 Open", { style: "Caption/12", colorToken: "color/text/secondary" });

      makeSegmented(body, [
        ["Open", true],
        ["Resolved", false],
      ]);

      makeGroupedCard(body, [
        { title: "Spindle Bearing Vibration", sub: "CNC-Mill-04 · 2m ago", val: "94% AI", state: "Critical", valToken: "color/status/critical" },
        { title: "Hydraulic Pressure Drift", sub: "Hydraulic-Press-02 · 14m ago", val: "88% AI", state: "Warning", valToken: "color/status/warning" },
        { title: "Spindle Thermal Rise", sub: "CNC-Mill-04 · 31m ago", val: "83% AI", state: "Warning", valToken: "color/status/warning" },
        { title: "Belt Tension Stabilized", sub: "Conveyor-Line-A · 2h ago", val: "Cleared", state: "Healthy", valToken: "color/text/secondary" },
      ]);

      addBottomNav(screen, "Alerts");
    }

    // -------------------------------------------------------------------------
    // SCREEN 06 · Work Orders
    // -------------------------------------------------------------------------
    {
      const { screen, body } = createScreen("06 · Work Orders", 5);

      const hdr = createAutoLayout("HORIZONTAL", { primaryAlign: "SPACE_BETWEEN", counterAlign: "CENTER" });
      appendWithSizing(body, hdr, "FILL", "HUG");
      addText(hdr, "Work Orders", { style: "Heading/24", colorToken: "color/text/primary" });
      addText(hdr, "+ New", { style: "Subtitle/15", colorToken: "color/accent/soft" });

      makeSegmented(body, [
        ["Active", true],
        ["Completed", false],
      ]);

      makeGroupedCard(body, [
        { title: "Replace Spindle Bearing", sub: "WO-1042 · CNC-Mill-04", val: "In Progress", state: "Critical", valToken: "color/accent/soft" },
        { title: "Inspect Relief Valve", sub: "WO-1039 · Hydraulic-Press-02", val: "Open", state: "Warning", valToken: "color/text/secondary" },
        { title: "Check Motor Winding", sub: "WO-1036 · CNC-Mill-04", val: "Open", state: "Warning", valToken: "color/text/secondary" },
        { title: "Calibrate Belt Sensor", sub: "WO-1031 · Conveyor-Line-A", val: "Done", state: "Healthy", valToken: "color/text/muted" },
      ]);

      addBottomNav(screen, "Orders");
    }

    // -------------------------------------------------------------------------
    // SCREEN 07 · Connect Edge Device
    // -------------------------------------------------------------------------
    {
      const { screen, body } = createScreen("07 · Connect Device", 6);
      addBackNav(body, "Connect Device", null);

      const mInput = TextInputComp.createInstance();
      appendWithSizing(body, mInput, "FILL", "HUG");
      setInstanceText(mInput, "FieldLabel", "Machine");
      setInstanceText(mInput, "InputValue", "CNC-Mill-04 · Line B");

      const hwCol = createAutoLayout("VERTICAL", { gap: 8 });
      appendWithSizing(body, hwCol, "FILL", "HUG");
      addText(hwCol, "Edge Hardware", { style: "Caption/12", colorToken: "color/text/secondary" });
      makeSegmented(hwCol, [
        ["ESP32", true],
        ["Arduino", false],
        ["Raspberry Pi", false],
      ]);

      const credCard = createAutoLayout("VERTICAL", {
        name: "Credentials",
        gap: 12,
        p: 16,
        fillHex: HEX["color/bg/surface"],
        fillVar: C["color/bg/surface"],
        strokeHex: HEX["color/border/hairline"],
        strokeVar: C["color/border/hairline"],
        radius: 16,
      });
      appendWithSizing(body, credCard, "FILL", "HUG");
      addText(credCard, "Device Credentials", { style: "Subtitle/15", colorToken: "color/text/primary" });

      for (const [k, v] of [
        ["X-Device-API-Key", "fp_dev_8f92c1b04e92a41c"],
        ["MQTT Topic", "factory/1/machine/1/telemetry"],
      ]) {
        const item = createAutoLayout("VERTICAL", { gap: 2 });
        credCard.appendChild(item);
        addText(item, k, { style: "Caption/12", colorToken: "color/text/secondary" });
        addText(item, v, {
          fontName: FONT_MONO,
          fontSize: 13,
          colorToken: "color/text/primary",
          wrap: true,
          fillWidth: true,
        });
      }

      const ctaWrap = createAutoLayout("VERTICAL", { px: 24, pb: 8 });
      appendWithSizing(screen, ctaWrap, "FILL", "HUG");
      const finBtn = priBtnVar.createInstance();
      appendWithSizing(ctaWrap, finBtn, "FILL", "FIXED");
      setInstanceText(finBtn, "Label", "Verify Heartbeat");

      addHomeBar(screen);
    }

    await Promise.all(pendingAsyncOps.splice(0, pendingAsyncOps.length));

    figma.viewport.scrollAndZoomIntoView(screenFrames);
    figma.notify("FactoryPulse Minimalist Design System + 7 Mobile Screens created!", { timeout: 5000 });
  } catch (err) {
    const msg = err && err.message ? err.message : String(err);
    figma.notify(`FactoryPulse Plugin Error: ${msg}`, { error: true, timeout: 8000 });
    throw err;
  } finally {
    figma.closePlugin();
  }
})();
