/* CIRA X AI — motion engine.
   No dependencies, no network, no build step. Everything here is progressive:
   if this file fails to load, the page is still complete and readable, because
   every hidden state is scoped to the `js` class on <html> and to motion.css.
   Every effect stops under prefers-reduced-motion. */
(function () {
  "use strict";

  var RM = window.matchMedia("(prefers-reduced-motion: reduce)");
  var reduced = RM.matches;
  var root = document.documentElement;

  function $(sel, ctx) { return (ctx || document).querySelector(sel); }
  function $$(sel, ctx) { return Array.prototype.slice.call((ctx || document).querySelectorAll(sel)); }
  function clamp(v, a, b) { return v < a ? a : v > b ? b : v; }
  function on(el, ev, fn, opt) { if (el) el.addEventListener(ev, fn, opt || false); }

  RM.addEventListener && RM.addEventListener("change", function (e) {
    reduced = e.matches;
    if (reduced) {
      $$("[data-reveal]").forEach(function (el) { el.classList.add("is-in"); });
      $$(".cov-row").forEach(function (el) { el.classList.add("is-in"); });
      $$("[data-count]").forEach(function (el) { el.textContent = el.getAttribute("data-count"); });
      root.classList.remove("is-leaving");
    }
  });

  /* ------------------------------------------------------------------ hero */

  var VERT = "#version 300 es\nin vec2 p;void main(){gl_Position=vec4(p,0.,1.);}";
  var FRAG = [
    "#version 300 es",
    "precision highp float;",
    "out vec4 o;",
    "uniform vec2 u_res;uniform float u_t;uniform vec2 u_m;uniform float u_q;",
    "float h21(vec2 p){p=fract(p*vec2(123.34,456.21));p+=dot(p,p+45.32);return fract(p.x*p.y);}",
    "float vn(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);",
    " float a=h21(i),b=h21(i+vec2(1,0)),c=h21(i+vec2(0,1)),d=h21(i+vec2(1,1));",
    " return mix(mix(a,b,f.x),mix(c,d,f.x),f.y);}",
    "float fbm(vec2 p){float s=0.,a=.5;for(int i=0;i<5;i++){s+=a*vn(p);p*=2.03;a*=.5;}return s;}",
    "void main(){",
    " vec2 uv=(gl_FragCoord.xy-.5*u_res)/u_res.y;",
    " vec2 p=uv*1.35;",
    " vec2 m=(u_m-.5*u_res)/u_res.y;",
    " float md=length(p-m);",
    " p+=(p-m)*.10*exp(-md*1.6);",
    " float t=u_t*.05;",
    " float f=fbm(p*1.7+vec2(t*.9,-t*.5));",
    " if(u_q>.5){f+=.30*fbm(p*3.4-vec2(t*.4,t*.3));}",
    " float v=f*9.;",
    " float d=abs(fract(v+.5)-.5);",
    " float line=1.-smoothstep(0.,.022,d);",
    " float glow=exp(-d*11.)*.32;",
    " vec3 navy=vec3(.024,.027,.047);",
    " vec3 blue=vec3(.102,.200,.874);",
    " vec3 violet=vec3(.353,.102,.918);",
    " vec3 tint=mix(blue,violet,clamp(f*1.25-.18,0.,1.));",
    " vec3 col=navy;",
    " col+=tint*line*.82;",
    " col+=tint*glow*.34;",
    " float sweep=smoothstep(.55,0.,abs(uv.y-uv.x*.30-sin(t*.55)*.35));",
    " col+=tint*sweep*.045;",
    " col+=violet*exp(-md*2.2)*.10;",
    " if(u_q>.5){vec2 g=abs(fract(p*22.)-.5);float dots=1.-smoothstep(0.,.055,max(g.x,g.y));",
    "  col+=vec3(.55,.62,.85)*dots*.030;}",
    " col+=(h21(gl_FragCoord.xy+u_t*60.)-.5)*.016;",
    " float vig=smoothstep(1.35,.25,length(uv*vec2(1.,1.05)));",
    " col*=mix(.55,1.,vig);",
    " o=vec4(col,1.);",
    "}"
  ].join("\n");

  function compile(gl, type, src) {
    var sh = gl.createShader(type);
    gl.shaderSource(sh, src);
    gl.compileShader(sh);
    if (!gl.getShaderParameter(sh, gl.COMPILE_STATUS)) {
      gl.deleteShader(sh);
      return null;
    }
    return sh;
  }

  function Hero(canvas, host) {
    this.canvas = canvas;
    this.host = host;
    this.gl = null;
    this.running = false;
    this.visible = true;
    this.dpr = 1;
    this.mouse = { x: 0, y: 0 };
    this.t = 0;
    this.last = 0;
  }

  Hero.prototype.init = function () {
    var gl = null;
    try {
      gl = this.canvas.getContext("webgl2", { antialias: false, alpha: false, powerPreference: "low-power" });
    } catch (e) { gl = null; }
    if (!gl) return false;

    var vs = compile(gl, gl.VERTEX_SHADER, VERT);
    var fs = compile(gl, gl.FRAGMENT_SHADER, FRAG);
    if (!vs || !fs) return false;
    var prog = gl.createProgram();
    gl.attachShader(prog, vs);
    gl.attachShader(prog, fs);
    gl.linkProgram(prog);
    if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) return false;
    gl.useProgram(prog);

    var buf = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, buf);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    var loc = gl.getAttribLocation(prog, "p");
    gl.enableVertexAttribArray(loc);
    gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);

    this.gl = gl;
    this.u = {
      res: gl.getUniformLocation(prog, "u_res"),
      t: gl.getUniformLocation(prog, "u_t"),
      m: gl.getUniformLocation(prog, "u_m"),
      q: gl.getUniformLocation(prog, "u_q")
    };
    this.resize();
    this.mouse = { x: this.w * 0.62, y: this.h * 0.42 };
    return true;
  };

  Hero.prototype.resize = function () {
    var gl = this.gl;
    var rect = this.canvas.getBoundingClientRect();
    var mobile = rect.width < 700;
    this.dpr = clamp(window.devicePixelRatio || 1, 1, mobile ? 1.25 : 1.6);
    this.w = Math.max(1, Math.round(rect.width * this.dpr));
    this.h = Math.max(1, Math.round(rect.height * this.dpr));
    this.canvas.width = this.w;
    this.canvas.height = this.h;
    this.quality = mobile ? 0 : 1;
    gl.viewport(0, 0, this.w, this.h);
  };

  Hero.prototype.draw = function (now) {
    var gl = this.gl;
    if (!gl) return;
    if (!this.last) this.last = now;
    var dt = Math.min(64, now - this.last);
    this.last = now;
    this.t += dt * 0.001;
    gl.uniform2f(this.u.res, this.w, this.h);
    gl.uniform1f(this.u.t, this.t);
    gl.uniform2f(this.u.m, this.mouse.x, this.h - this.mouse.y);
    gl.uniform1f(this.u.q, this.quality);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
  };

  Hero.prototype.loop = function (now) {
    if (!this.running) return;
    if (this.visible && !document.hidden) this.draw(now);
    window.requestAnimationFrame(this.loop.bind(this));
  };

  Hero.prototype.start = function () {
    if (this.running || !this.gl) return;
    this.running = true;
    this.last = 0;
    window.requestAnimationFrame(this.loop.bind(this));
  };

  Hero.prototype.stop = function () { this.running = false; };

  function initHero() {
    var host = $(".hero");
    var canvas = $(".hero .fx");
    if (!host || !canvas) return;

    var hero = new Hero(canvas, host);
    if (!hero.init()) return; // no WebGL: the cover image and the CSS gradient carry the hero
    host.classList.add("is-gl");

    if (reduced) {
      hero.draw(0);
      return;
    }

    host.classList.add("is-live");
    hero.start();

    var pending = false;
    function pointer(x, y) {
      var r = canvas.getBoundingClientRect();
      hero.mouse.x = (x - r.left) * hero.dpr;
      hero.mouse.y = (y - r.top) * hero.dpr;
      host.style.setProperty("--mx", (x - r.left) + "px");
      host.style.setProperty("--my", (y - r.top) + "px");
    }
    on(window, "pointermove", function (e) {
      if (pending) return;
      pending = true;
      window.requestAnimationFrame(function () { pending = false; pointer(e.clientX, e.clientY); });
    }, { passive: true });

    var rt;
    on(window, "resize", function () {
      clearTimeout(rt);
      rt = setTimeout(function () { hero.resize(); if (reduced) hero.draw(0); }, 180);
    });

    if ("IntersectionObserver" in window) {
      new IntersectionObserver(function (entries) {
        entries.forEach(function (en) { hero.visible = en.isIntersecting; });
      }, { threshold: 0 }).observe(host);
    }
    on(document, "visibilitychange", function () {
      if (!document.hidden && !reduced) hero.start();
    });
  }

  /* --------------------------------------------------------------- reveals */

  function initReveals() {
    $$("[data-stagger]").forEach(function (group) {
      Array.prototype.forEach.call(group.children, function (child, i) {
        child.style.setProperty("--i", i);
        if (!child.hasAttribute("data-reveal")) child.setAttribute("data-reveal", "");
      });
    });
    $$(".cov-row").forEach(function (row, i) {
      row.style.setProperty("--i", i);
      row.setAttribute("data-reveal", "fade");
    });

    /* REVEAL-FAILSAFE: nothing may stay invisible because an observer, a transition or a slow
       machine did not finish. After a moment every reveal is shown, whatever happened. */
    // Nothing on this page may depend on a scroll event to become visible. The diagram nodes,
    // the links between them and the section rules are all part of that promise.
    var showAll = function () {
      $$("[data-reveal], .flow .node, .flow .link-line, .flow .flow-note, .graph .node, .graph .edge, .rule-line")
        .forEach(function (el) { el.classList.add("is-in"); });
    };
    window.addEventListener("load", function () { setTimeout(showAll, 400); });
    setTimeout(showAll, 1200);
    var items = $$("[data-reveal]");
    if (reduced || !("IntersectionObserver" in window)) {
      items.forEach(function (el) { el.classList.add("is-in"); });
      return;
    }
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) {
        if (!en.isIntersecting) return;
        en.target.classList.add("is-in");
        io.unobserve(en.target);
      });
    }, { rootMargin: "0px 0px -10% 0px", threshold: 0.08 });
    items.forEach(function (el) { io.observe(el); });

    // safety net: anything already on screen must not stay invisible if the observer never fires
    setTimeout(function () {
      $$("[data-reveal]").forEach(function (el) {
        if (!el.classList.contains("is-in") && el.getBoundingClientRect().top < window.innerHeight) {
          el.classList.add("is-in");
        }
      });
    }, 2500);

    var heads = $$("h2[data-reveal]");
    heads.forEach(function (h) {
      var io2 = new IntersectionObserver(function (entries) {
        entries.forEach(function (en) {
          if (en.isIntersecting) { h.classList.add("is-in"); io2.unobserve(h); }
        });
      }, { threshold: 0.4 });
      io2.observe(h);
    });
  }

  /* -------------------------------------------------------------- counters */

  /* The hero figures are static text on purpose: a count-up that can stall leaves a
     wrong number on the page, and a wrong number is worse than a plain one. */
  function initCounters() {
    $$("[data-count]").forEach(function (el) { el.textContent = el.getAttribute("data-count"); });
  }

  /* ------------------------------------------------------------------ flow */

  function initFlow() {
    var svg = $("svg.flow");
    if (!svg) return;
    var nodes = $$(".node", svg);
    var lines = $$(".link-line", svg);
    var pulse = $(".pulse", svg);

    nodes.forEach(function (n, i) { n.style.setProperty("--i", i); });

    function run() {
      nodes.forEach(function (n) { n.classList.add("is-in"); });
      lines.forEach(function (l) { l.classList.add("is-in"); });
      $$(".flow-note", svg).forEach(function (n) { n.classList.add("is-in"); });
      if (!reduced && pulse) startPulse();
    }

    if (reduced || !("IntersectionObserver" in window)) { run(); return; }
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) {
        if (en.isIntersecting) { run(); io.unobserve(en.target); }
      });
    }, { threshold: 0.25 });
    io.observe(svg);

    function startPulse() {
      var x0 = 1025, x1 = 150, y = 62;
      var t0 = 0, cycle = 3600;
      svg.classList.add("is-running");
      function step(now) {
        if (!t0) t0 = now;
        var p = ((now - t0) % cycle) / cycle;
        var e = p < 0.15 ? p / 0.15 * 0.5 : 0.5 + (p - 0.15) / 0.85 * 0.5;
        pulse.setAttribute("cx", String(x0 + (x1 - x0) * e));
        pulse.setAttribute("cy", String(y));
        window.requestAnimationFrame(step);
      }
      window.requestAnimationFrame(step);
    }
  }

  /* ----------------------------------------------------------------- graph */

  function initGraph() {
    var svg = $("svg.graph");
    var panel = $(".graph-read");
    if (!svg || !panel) return;

    var nodes = $$(".node", svg);
    var edges = $$(".edge", svg);
    var data = {};
    try { data = JSON.parse(($("#graph-data") || {}).textContent || "{}"); } catch (e) { data = {}; }

    function relations(id) {
      return (data.relations && data.relations[id]) || [];
    }

    function render(id) {
      var node = (data.nodes || []).filter(function (n) { return n.id === id; })[0];
      if (!node) return;
      var rel = relations(id);
      var html = '<div class="g-id"><bdi>' + node.id + "</bdi></div>" +
        '<div class="g-ty">' + node.ty + "</div>";
      if (rel.length) {
        html += "<ul>" + rel.map(function (r) {
          return "<li><b>" + r.verb + "</b><span><bdi>" + r.other + "</bdi></span></li>";
        }).join("") + "</ul>";
      } else {
        html += '<p class="hint">لا علاقات مسجّلة لهذا الكيان.</p>';
      }
      panel.innerHTML = html;
    }

    function focusNode(id) {
      nodes.forEach(function (n) {
        var own = n.getAttribute("data-id") === id;
        n.classList.toggle("is-dim", !own && !!id);
        n.classList.toggle("is-sel", own && !!id);
      });
      edges.forEach(function (e) {
        var hit = id && (e.getAttribute("data-from") === id || e.getAttribute("data-to") === id);
        e.classList.toggle("is-hl", !!hit);
        e.classList.toggle("is-dim", !!id && !hit);
      });
      if (id) render(id);
    }

    var pinned = null;
    nodes.forEach(function (n) {
      var id = n.getAttribute("data-id");
      n.setAttribute("tabindex", "0");
      n.setAttribute("role", "button");
      on(n, "pointerenter", function () { if (!pinned) focusNode(id); });
      on(n, "pointerleave", function () { if (!pinned) focusNode(null); });
      on(n, "focus", function () { if (!pinned) focusNode(id); });
      on(n, "blur", function () { if (!pinned) focusNode(null); });
      function toggle(ev) {
        if (ev.type === "keydown" && ev.key !== "Enter" && ev.key !== " ") return;
        if (ev.type === "keydown") ev.preventDefault();
        pinned = pinned === id ? null : id;
        focusNode(pinned);
      }
      on(n, "click", toggle);
      on(n, "keydown", toggle);
    });

    if (reduced || !("IntersectionObserver" in window)) {
      nodes.forEach(function (n) { n.classList.add("is-in"); });
      edges.forEach(function (e) { e.classList.add("is-in"); });
      return;
    }
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) {
        if (!en.isIntersecting) return;
        io.unobserve(en.target);
        nodes.forEach(function (n, i) {
          setTimeout(function () { n.classList.add("is-in"); }, i * 45);
        });
        edges.forEach(function (e, i) {
          setTimeout(function () { e.classList.add("is-in"); }, 260 + i * 35);
        });
      });
    }, { threshold: 0.2 });
    io.observe(svg);
  }

  /* ------------------------------------------------- chrome: rail, header */

  function initChrome() {
    var rail = $(".rail i");
    var top = $(".top");
    var ticking = false;

    function update() {
      ticking = false;
      var h = document.documentElement.scrollHeight - window.innerHeight;
      var p = h > 0 ? clamp(window.scrollY / h, 0, 1) : 0;
      if (rail) rail.style.height = (p * 100).toFixed(2) + "%";
      if (top) top.classList.toggle("is-stuck", window.scrollY > 6);
    }
    on(window, "scroll", function () {
      if (ticking) return;
      ticking = true;
      window.requestAnimationFrame(update);
    }, { passive: true });
    update();

    if (reduced) return;

    var hero = $(".hero");
    var cover = $(".hero .cover");
    var inner = $(".hero .inner");
    var pTick = false;
    on(window, "scroll", function () {
      if (pTick) return;
      pTick = true;
      window.requestAnimationFrame(function () {
        pTick = false;
        if (!hero) return;
        var y = window.scrollY;
        if (y > hero.offsetHeight * 1.2) return;
        if (cover) cover.style.setProperty("--py", (y * 0.16).toFixed(1) + "px");
        if (inner) inner.style.setProperty("--py-inner", (y * 0.05).toFixed(1) + "px");
      });
    }, { passive: true });

    // which section is on screen
    var links = $$(".top nav a[href^='#']");
    if (links.length && "IntersectionObserver" in window) {
      var map = {};
      links.forEach(function (a) {
        var id = a.getAttribute("href").slice(1);
        var sec = document.getElementById(id);
        if (sec) map[id] = a;
      });
      var io = new IntersectionObserver(function (entries) {
        entries.forEach(function (en) {
          if (!en.isIntersecting) return;
          links.forEach(function (a) { a.classList.remove("is-current"); });
          var a = map[en.target.id];
          if (a) a.classList.add("is-current");
        });
      }, { rootMargin: "-45% 0px -50% 0px" });
      Object.keys(map).forEach(function (id) { io.observe(document.getElementById(id)); });
    }
  }

  /* ------------------------------------------------------- pointer light */

  function initSpotlight() {
    if (reduced || !window.matchMedia("(hover: hover)").matches) return;
    var sel = ".card,.pillar,.rule,.prow,.sector";
    var queued = null, last = null;
    on(document, "pointermove", function (e) {
      var card = e.target.closest && e.target.closest(sel);
      if (!card) return;
      last = { card: card, x: e.clientX, y: e.clientY };
      if (queued) return;
      queued = window.requestAnimationFrame(function () {
        queued = null;
        var r = last.card.getBoundingClientRect();
        last.card.style.setProperty("--cx", (last.x - r.left) + "px");
        last.card.style.setProperty("--cy", (last.y - r.top) + "px");
      });
    }, { passive: true });
  }

  /* ------------------------------------------------------- page transition */

  function initTransitions() {
    if (reduced) return;
    on(document, "click", function (e) {
      var a = e.target.closest && e.target.closest("a[href]");
      if (!a) return;
      if (e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0) return;
      var href = a.getAttribute("href");
      if (!href || href.charAt(0) === "#" || a.target === "_blank" || a.hasAttribute("download")) return;
      if (a.origin && a.origin !== window.location.origin) return;
      e.preventDefault();
      root.classList.add("is-leaving");
      setTimeout(function () { window.location.href = a.href; }, 170);
    });
  }

  function boot() {
    initHero();
    initReveals();
    initCounters();
    initFlow();
    initGraph();
    initChrome();
    initSpotlight();
    initTransitions();
  }

  if (document.readyState === "loading") on(document, "DOMContentLoaded", boot);
  else boot();
})();
