/* ══════════════════════════════════════════════════════════════════════
   全知圣殿 · 机魂齿轮工坊 / Sanctum Gears
   Lightweight procedural cog geometry for the local SVG ornaments.
   No dependencies. All geometry is generated offline in the browser.
   ══════════════════════════════════════════════════════════════════════ */
(function (global) {
  'use strict';

  var TAU = Math.PI * 2;

  function num(value, fallback) {
    var n = Number(value);
    return Number.isFinite(n) ? n : fallback;
  }

  function pt(radius, angle) {
    return [radius * Math.cos(angle), radius * Math.sin(angle)];
  }

  function f(n) {
    return Math.round(n * 100) / 100;
  }

  function circleSubpath(cx, cy, r) {
    // Two half arcs; direction does not matter because evenodd fill is used.
    return 'M' + f(cx + r) + ' ' + f(cy) +
      'A' + f(r) + ' ' + f(r) + ' 0 1 0 ' + f(cx - r) + ' ' + f(cy) +
      'A' + f(r) + ' ' + f(r) + ' 0 1 0 ' + f(cx + r) + ' ' + f(cy) + 'Z';
  }

  /**
   * Build a cog outline with trapezoidal teeth, curved roots, a central bore
   * and optional round lightening cut-outs arranged like spokes.
   */
  function gearPath(opts) {
    opts = opts || {};
    var teeth = Math.max(4, Math.round(num(opts.teeth, 12)));
    var outerR = Math.max(1, num(opts.radius, 40));
    var rootR = Math.min(outerR - 0.5, Math.max(0.6, num(opts.root, outerR * 0.82)));
    var holeR = Math.max(0, Math.min(rootR - 0.5, num(opts.hole, rootR * 0.3)));
    var spokes = Math.max(0, Math.round(num(opts.spokes, 0)));
    var phase = num(opts.phase, 0);
    var step = TAU / teeth;
    var d = '';

    for (var i = 0; i < teeth; i++) {
      var a0 = phase + i * step + step * 0.07;
      var a1 = phase + i * step + step * 0.18;
      var a2 = phase + i * step + step * 0.40;
      var a3 = phase + i * step + step * 0.51;
      var an = phase + (i + 1) * step + step * 0.07;
      var p0 = pt(rootR, a0);
      var p1 = pt(outerR, a1);
      var p2 = pt(outerR, a2);
      var p3 = pt(rootR, a3);
      var pn = pt(rootR, an);

      d += (i === 0 ? 'M' : 'L') + f(p0[0]) + ' ' + f(p0[1]);
      d += 'L' + f(p1[0]) + ' ' + f(p1[1]);
      d += 'A' + f(outerR) + ' ' + f(outerR) + ' 0 0 1 ' + f(p2[0]) + ' ' + f(p2[1]);
      d += 'L' + f(p3[0]) + ' ' + f(p3[1]);
      d += 'A' + f(rootR) + ' ' + f(rootR) + ' 0 0 1 ' + f(pn[0]) + ' ' + f(pn[1]);
    }
    d += 'Z';

    if (holeR > 0.2) {
      d += circleSubpath(0, 0, holeR);
    }

    // Lightening windows between hub and rim.
    if (spokes > 0 && rootR - holeR > 4) {
      var span = rootR - holeR;
      var requested = num(opts.cut, span * 0.21);
      var hubMargin = Math.max(1.6, span * 0.15);
      var rimMargin = Math.max(1.6, span * 0.16);
      var maxCut = Math.max(0.8, (span - hubMargin - rimMargin) / 2);
      var cutR = Math.min(requested, maxCut);
      var ringR = holeR + hubMargin + cutR;
      for (var k = 0; k < spokes; k++) {
        var ang = phase - Math.PI / 2 + k * (TAU / spokes);
        d += circleSubpath(ringR * Math.cos(ang), ringR * Math.sin(ang), cutR);
      }
    }

    return d;
  }

  function readNumber(el, name, fallback) {
    var raw = el.getAttribute(name);
    return raw === null || raw === '' ? fallback : num(raw, fallback);
  }

  /**
   * Fill every <g data-gear> in the document with its geometric path.
   * Geometry is centred on (0,0); each group keeps its own transform.
   */
  function hydrate(root) {
    var scope = root || document;
    var nodes = scope.querySelectorAll('[data-gear]:not([data-gear-ready])');
    var count = 0;
    for (var i = 0; i < nodes.length; i++) {
      var el = nodes[i];
      var d = gearPath({
        teeth: readNumber(el, 'data-teeth', 12),
        radius: readNumber(el, 'data-radius', 40),
        root: readNumber(el, 'data-root', readNumber(el, 'data-radius', 40) * 0.82),
        hole: readNumber(el, 'data-hole', 0),
        spokes: readNumber(el, 'data-spokes', 0),
        cut: readNumber(el, 'data-cut', undefined),
        phase: readNumber(el, 'data-phase', 0)
      });
      var ns = 'http://www.w3.org/2000/svg';
      var path = document.createElementNS(ns, 'path');
      path.setAttribute('d', d);
      path.setAttribute('fill-rule', 'evenodd');
      path.setAttribute('clip-rule', 'evenodd');
      path.setAttribute('class', 'gear-path');
      el.appendChild(path);
      el.setAttribute('data-gear-ready', '1');
      count++;
    }
    return count;
  }

  global.SanctumGears = {
    version: '1.0.0',
    gearPath: gearPath,
    hydrate: hydrate
  };
})(window);
