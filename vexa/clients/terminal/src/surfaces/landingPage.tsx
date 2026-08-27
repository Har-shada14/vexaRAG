"use client";
import { useEffect, useState } from "react";
import styles from "./landingPage.module.css";

export function LandingPage() {
  const [theme, setTheme] = useState<"light" | "dark" | "system">("system");

  useEffect(() => {
    const toggleTheme = () => {
      const root = document.documentElement;
      const current = root.getAttribute("data-theme");
      const next = current === "dark" ? "light" : "dark";
      root.setAttribute("data-theme", next);
      setTheme(next);
      localStorage.setItem("vexa.terminal.theme", next);
    };

    const btn = document.querySelector(".theme-btn") as HTMLElement;
    if (btn) btn.addEventListener("click", toggleTheme);

    return () => {
      if (btn) btn.removeEventListener("click", toggleTheme);
    };
  }, []);

  return (
    <div className={styles.wrapper}>
      <style>{landingPageCSS}</style>

      {/* NAV */}
      <nav className="nav">
        <div className="nav-in">
          <a href="/" className="brand">
            <svg className="brand-logo" viewBox="0 0 200 60" fill="none">
              <text x="10" y="45" fontSize="36" fontWeight="800" fill="currentColor">Enterprise Brain</text>
            </svg>
          </a>
          <div className="nav-links">
            <a href="#features">Features</a>
            <a href="#process">How It Works</a>
            <a href="#use-cases">Use Cases</a>
          </div>
          <div className="nav-actions">
            <button className="theme-btn">
              <svg className="ico sun" viewBox="0 0 24 24"><circle cx="12" cy="12" r="5"/><line x1="12" y1="1" x2="12" y2="3"/><line x1="12" y1="21" x2="12" y2="23"/><line x1="4.22" y1="4.22" x2="5.64" y2="5.64"/><line x1="18.36" y1="18.36" x2="19.78" y2="19.78"/><line x1="1" y1="12" x2="3" y2="12"/><line x1="21" y1="12" x2="23" y2="12"/><line x1="4.22" y1="19.78" x2="5.64" y2="18.36"/><line x1="18.36" y1="5.64" x2="19.78" y2="4.22"/></svg>
              <svg className="ico moon" viewBox="0 0 24 24"><path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/></svg>
            </button>
          </div>
        </div>
      </nav>

      {/* HERO */}
      <section className="hero">
        <svg id="net" viewBox="0 0 800 600" preserveAspectRatio="none">
          <defs>
            <pattern id="grid" width="50" height="50" patternUnits="userSpaceOnUse">
              <path d="M 50 0 L 0 0 0 50" fill="none" stroke="rgba(255,255,255,.1)" strokeWidth="1"/>
            </pattern>
          </defs>
          <rect width="800" height="600" fill="url(#grid)" />
        </svg>
        <div className="hero-in reveal in">
          <div>
            <div className="pill">🚀 Next Generation</div>
            <h1>Enterprise <span className="k">Brain</span> for <span className="b">AI</span></h1>
            <p className="sub">AI-first knowledge worker terminal</p>
            <p className="desc">Transform how your enterprise captures, processes, and leverages meeting intelligence with Claude AI.</p>
            <div className="hero-cta">
              <a href="/terminal" className="btn btn-p">
                <span>Launch Terminal</span>
                <svg className="ico" viewBox="0 0 24 24"><polyline points="5 12 19 12"></polyline><polyline points="12 5 19 12 12 19"></polyline></svg>
              </a>
            </div>
            <div className="hero-chips">
              <span>Real-time Transcription</span>
              <span>AI-Powered Notes</span>
              <span>Knowledge Graph</span>
            </div>
          </div>
          <div className="hero-visual">
            <div className="console in">
              <div className="con-top">
                <div className="rec"></div>
                <b>Live Session</b>
                <span className="who">MEETING #4821</span>
              </div>
              <div className="spk in">
                <div className="av" style={{'--sc': '#3FB6B0'} as any}>VP</div>
                <div className="spk-b">
                  <div className="spk-n">VICTORIA PATTERSON</div>
                  <div className="wv">
                    {[...Array(12)].map((_, i) => <i key={i}></i>)}
                  </div>
                </div>
              </div>
              <div className="note-out">
                <div className="nh">
                  <svg className="ico" viewBox="0 0 24 24"><path d="M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2z"/></svg>
                  AI Notes
                </div>
                <div className="nl"></div>
                <div className="nl"></div>
                <div className="nl"></div>
              </div>
            </div>
            <div className="float f1">
              <div className="icon-badge cyan">
                <svg className="ico" viewBox="0 0 24 24"><polyline points="22 12 18 12 15 21 9 3 6 12 2 12"></polyline></svg>
              </div>
              <div>Real-time<small>Insights</small></div>
            </div>
            <div className="float f2">
              <div className="icon-badge green">
                <svg className="ico" viewBox="0 0 24 24"><polyline points="20 6 9 17 4 12"></polyline></svg>
              </div>
              <div>100% Accurate<small>Transcription</small></div>
            </div>
          </div>
        </div>
      </section>

      {/* STATS */}
      <section className="stats">
        <div className="wrap">
          <div className="stats-grid">
            <div className="stat">
              <div className="num">50K+</div>
              <div className="lbl">Meetings Processed</div>
            </div>
            <div className="stat">
              <div className="num">99.9%</div>
              <div className="lbl">Accuracy Rate</div>
            </div>
            <div className="stat">
              <div className="num">10M+</div>
              <div className="lbl">Hours Transcribed</div>
            </div>
            <div className="stat">
              <div className="num">24/7</div>
              <div className="lbl">Availability</div>
            </div>
          </div>
        </div>
      </section>

      {/* FEATURES */}
      <section id="features">
        <div className="wrap">
          <div className="sec-head reveal in">
            <span className="eyebrow">Capabilities</span>
            <h2>Everything you need for <span className="hl">intelligent meetings</span></h2>
            <p>Comprehensive tools to capture, analyze, and act on meeting intelligence</p>
          </div>
          <div className="grid-3 reveal in d1">
            {[
              { icon: "📝", title: "Real-time Transcription", desc: "Accurate transcription as meetings happen" },
              { icon: "🧠", title: "AI-Powered Analysis", desc: "Claude AI extracts insights automatically" },
              { icon: "🔗", title: "Knowledge Graph", desc: "Build relationships between meetings and topics" },
            ].map((item, i) => (
              <div key={i} className="card">
                <div className="icon-badge" style={{ fontSize: "24px" }}>{item.icon}</div>
                <h3>{item.title}</h3>
                <p>{item.desc}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* PROCESS */}
      <section id="process">
        <div className="wrap">
          <div className="sec-head reveal in">
            <span className="eyebrow">How It Works</span>
            <h2>Four steps to <span className="hl">intelligence</span></h2>
          </div>
          <div className="flow reveal in d2">
            {[
              { num: "1", icon: "🎯", title: "Join Meeting", desc: "Bot joins your meeting automatically" },
              { num: "2", icon: "📢", title: "Capture Audio", desc: "Crystal-clear audio capture and processing" },
              { num: "3", icon: "⚡", title: "AI Analysis", desc: "Claude AI processes in real-time" },
              { num: "4", icon: "📊", title: "Knowledge", desc: "Insights ready immediately after" },
            ].map((item, i) => (
              <div key={i} className="fstep">
                <span className="num">{item.num}</span>
                <div className="fdot">
                  <span style={{ fontSize: "18px" }}>{item.icon}</span>
                </div>
                <div className="fbody">
                  <h4>{item.title}</h4>
                  <p>{item.desc}</p>
                </div>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* CTA */}
      <section className="band-teal" style={{ padding: "60px 0" }}>
        <div className="wrap" style={{ textAlign: "center" }}>
          <h2 style={{ fontSize: "2.2rem", marginBottom: "20px" }}>Ready to Transform Your Meetings?</h2>
          <p style={{ fontSize: "16px", marginBottom: "30px", maxWidth: "600px", margin: "0 auto 30px" }}>
            Join enterprises using Enterprise Brain to capture and leverage meeting intelligence.
          </p>
          <a href="/terminal" className="btn btn-p" style={{ fontSize: "16px", padding: "14px 28px" }}>
            Get Started Now
          </a>
        </div>
      </section>

      {/* FOOTER */}
      <footer style={{ background: "var(--surface)", padding: "40px 0", borderTop: "1px solid var(--border)", textAlign: "center" }}>
        <div className="wrap">
          <p style={{ color: "var(--muted)", marginBottom: "0" }}>
            © 2024 Enterprise Brain. Built with Claude AI and Next.js.
          </p>
        </div>
      </footer>
    </div>
  );
}

const landingPageCSS = `
:root{
  --ff:"Segoe UI",-apple-system,BlinkMacSystemFont,"Inter",Roboto,"Helvetica Neue",Arial,sans-serif;
  --mono:ui-monospace,Consolas,"Courier New",monospace;
  --blue:#1A827E; --blue-700:#12615E; --blue-400:#4FA6A2; --blue-050:#e4f2f1;
  --green:#1E938E; --green-050:#e4f2f1;
  --cyan:#2AA39E; --cyan-050:#dff2f0;
  --bg:#eef5f4; --surface:#ffffff; --surface-2:#e7f0ef;
  --text:#0c1a2b; --muted:#5b6c7e; --faint:#8a9bad;
  --border:#d9e8e6;
  --red:#E74C3C; --red-600:#cf3b2c; --red-050:#fde8e5;
  --amber:#f5a623; --amber-050:#fdf2dd;
  --shadow-sm:0 2px 8px rgba(26,130,126,.06);
  --shadow:0 14px 40px rgba(26,130,126,.10);
  --shadow-lg:0 30px 70px rgba(26,130,126,.16);
  --grad-hero:#166B67; --grad-soft:#e6f4f2;
  --r:18px; --r-lg:26px; --maxw:1180px;
  color-scheme:light;
}
@media (prefers-color-scheme:dark){ :root:not([data-theme="light"]){
  --bg:#06120f; --surface:#16332f; --surface-2:#0c211e;
  --text:#e9f0f8; --muted:#a3b4c7; --faint:#7f93a8;
  --border:#28524d;
  --blue:#3FB6B0; --blue-700:#4FA6A2; --blue-400:#6FD0C9; --blue-050:#103330;
  --cyan:#3FB6B0; --cyan-050:#0d2c2a; --green:#34C76A; --green-050:#103330;
  --red:#E74C3C; --red-600:#E74C3C; --red-050:#3a1a15;
  --amber:#E8A33D; --amber-050:#33280d;
  --grad-soft:#0b2321;
  --shadow-sm:inset 0 1px 0 rgba(255,255,255,.07), 0 2px 12px rgba(0,0,0,.5);
  --shadow:inset 0 1px 0 rgba(255,255,255,.08), 0 16px 40px rgba(0,0,0,.6);
  --shadow-lg:inset 0 1px 0 rgba(255,255,255,.09), 0 30px 66px rgba(0,0,0,.7);
  color-scheme:dark;
}}
:root[data-theme="dark"]{
  --bg:#06120f; --surface:#16332f; --surface-2:#0c211e;
  --text:#e9f0f8; --muted:#a3b4c7; --faint:#7f93a8;
  --border:#28524d;
  --blue:#3FB6B0; --blue-700:#4FA6A2; --blue-400:#6FD0C9; --blue-050:#103330;
  --cyan:#3FB6B0; --cyan-050:#0d2c2a; --green:#34C76A; --green-050:#103330;
  --red:#E74C3C; --red-600:#E74C3C; --red-050:#3a1a15;
  --amber:#E8A33D; --amber-050:#33280d;
  --grad-soft:#0b2321;
  --shadow-sm:inset 0 1px 0 rgba(255,255,255,.07), 0 2px 12px rgba(0,0,0,.5);
  --shadow:inset 0 1px 0 rgba(255,255,255,.08), 0 16px 40px rgba(0,0,0,.6);
  --shadow-lg:inset 0 1px 0 rgba(255,255,255,.09), 0 30px 66px rgba(0,0,0,.7);
  color-scheme:dark;
}

:root[data-theme="dark"] .card,:root[data-theme="dark"] .fstep{border-color:#2f5f59;}
@media (prefers-color-scheme:dark){
  :root:not([data-theme="light"]) .card,:root:not([data-theme="light"]) .fstep{border-color:#2f5f59;}
}

*{box-sizing:border-box;}
html{scroll-behavior:smooth;}
body{margin:0;background:var(--bg);color:var(--text);font-family:var(--ff);font-size:16px;line-height:1.6;-webkit-font-smoothing:antialiased;}
.wrap{max-width:var(--maxw);margin:0 auto;padding:0 26px;}
section{padding:82px 0;}
h1,h2{margin:0;font-weight:800;letter-spacing:-.4px;text-wrap:balance;}
h3,h4{margin:0;font-weight:650;letter-spacing:-.15px;text-wrap:balance;}
p{margin:0;color:var(--muted);}
a{color:inherit;text-decoration:none;}
.ico{width:24px;height:24px;fill:none;stroke:currentColor;stroke-width:2;stroke-linecap:round;stroke-linejoin:round;}

.nav{position:sticky;top:0;z-index:60;background:color-mix(in srgb,var(--bg) 88%,transparent);backdrop-filter:blur(10px);border-bottom:1px solid var(--border);}
.nav-in{display:flex;align-items:center;justify-content:space-between;gap:18px;padding:13px 26px;}
.brand{display:flex;align-items:center;text-decoration:none;}
.brand-logo{height:46px;width:auto;display:block;}
.nav-links{display:flex;gap:24px;font-size:14px;font-weight:600;color:var(--muted);}
.nav-links a{text-decoration:none;padding:4px 0;border-bottom:2px solid transparent;transition:color .18s ease;}
.nav-links a:hover{color:var(--blue);border-bottom-color:var(--blue);}
.nav-actions{display:flex;align-items:center;gap:12px;}
.theme-btn{width:38px;height:38px;border-radius:50%;border:1px solid var(--border);background:var(--surface);color:var(--muted);display:flex;align-items:center;justify-content:center;cursor:pointer;box-shadow:var(--shadow-sm);transition:transform .18s ease,color .18s ease;padding:0;}
.theme-btn:hover{transform:translateY(-2px);color:var(--blue);border-color:var(--blue);}
.theme-btn .ico{width:18px;height:18px;}
.theme-btn .moon{display:none;}
:root[data-theme="dark"] .theme-btn .moon{display:block;}
:root[data-theme="dark"] .theme-btn .sun{display:none;}

.reveal{opacity:0;translate:0 20px;transition:opacity .8s cubic-bezier(.16,.84,.24,1),translate .8s cubic-bezier(.16,.84,.24,1);}
.reveal.in{opacity:1;translate:0 0;}
.d1{transition-delay:.09s}.d2{transition-delay:.18s}.d3{transition-delay:.27s}

.hero{position:relative;padding:0;overflow:hidden;isolation:isolate;background:var(--grad-hero);color:#fff;}
.hero::after{content:"";position:absolute;inset:0;z-index:1;pointer-events:none;background:radial-gradient(1000px 500px at 78% -10%,rgba(255,255,255,.18),transparent 60%);}
#net{position:absolute;inset:0;width:100%;height:100%;display:block;z-index:0;opacity:.5;}
.hero-in{position:relative;z-index:2;display:grid;grid-template-columns:1.05fr .95fr;gap:46px;align-items:center;padding:66px 26px 74px;max-width:var(--maxw);margin:0 auto;}
@media(max-width:900px){.hero-in{grid-template-columns:1fr;gap:34px;}}
.pill{display:inline-flex;align-items:center;gap:7px;font-family:var(--mono);font-size:11px;font-weight:700;letter-spacing:.07em;text-transform:uppercase;color:#fff;background:rgba(255,255,255,.14);border:1px solid rgba(255,255,255,.28);padding:7px 14px;border-radius:999px;backdrop-filter:blur(6px);}
.hero h1{font-size:clamp(2rem,4.2vw,3rem);line-height:1.08;margin:16px 0 0;}
.hero h1 .k{color:#fff;}.hero h1 .b{color:#E74C3C;}
.sub{margin-top:8px;font-size:16.5px;font-weight:700;color:#eafaf8;}
.desc{margin-top:12px;font-size:14.8px;max-width:52ch;color:#d4ece8;}
.hero-cta{display:flex;gap:12px;margin-top:24px;flex-wrap:wrap;}
.btn{display:inline-flex;align-items:center;gap:8px;font-size:14px;font-weight:700;padding:12px 20px;border-radius:11px;text-decoration:none;cursor:pointer;border:1px solid transparent;transition:transform .18s ease,box-shadow .18s ease;background:#fff;color:var(--blue-700);box-shadow:0 10px 26px rgba(0,0,0,.18);}
.btn:hover{transform:translateY(-2px);filter:brightness(1.07);}
.btn .ico{width:17px;height:17px;}
.hero-chips{display:flex;flex-wrap:wrap;gap:7px;margin-top:20px;}
.hero-chips span{font-family:var(--mono);font-size:10px;font-weight:700;letter-spacing:.06em;text-transform:uppercase;color:#eafaf8;background:rgba(255,255,255,.13);border:1px solid rgba(255,255,255,.26);padding:6px 12px;border-radius:999px;}

.console{background:rgba(255,255,255,.10);border:1px solid rgba(255,255,255,.24);border-radius:var(--r);box-shadow:var(--shadow-lg);backdrop-filter:blur(12px);padding:16px 18px;color:#fff;}
.con-top{display:flex;align-items:center;gap:8px;padding-bottom:11px;border-bottom:1px solid rgba(255,255,255,.22);margin-bottom:13px;}
.rec{width:9px;height:9px;border-radius:50%;background:var(--red);animation:recPulse 1.6s ease-in-out infinite;}
@keyframes recPulse{0%,100%{opacity:1;box-shadow:0 0 0 0 color-mix(in srgb,var(--red) 55%,transparent);}60%{opacity:.7;box-shadow:0 0 0 7px transparent;}}
.con-top b{font-size:12.5px;font-weight:700;}
.con-top .who{margin-left:auto;font-family:var(--mono);font-size:10px;color:rgba(255,255,255,.6);letter-spacing:.05em;text-transform:uppercase;}
.spk{display:flex;align-items:center;gap:10px;padding:7px 0;}
.av{width:26px;height:26px;border-radius:50%;flex:none;display:flex;align-items:center;justify-content:center;font-family:var(--mono);font-size:10px;font-weight:700;color:#fff;background:var(--sc);}
.spk-b{flex:1;min-width:0;}
.spk-n{font-family:var(--mono);font-size:10px;font-weight:700;color:rgba(255,255,255,.8);letter-spacing:.04em;text-transform:uppercase;}
.wv{display:flex;align-items:flex-end;gap:2.5px;height:15px;margin-top:3px;}
.wv i{flex:1;background:rgba(255,255,255,.6);border-radius:1.5px;opacity:.5;height:100%;transform-origin:bottom;transform:scaleY(.3);animation:wvB 1.2s ease-in-out infinite;}
.wv i:nth-child(2){animation-delay:.1s}.wv i:nth-child(3){animation-delay:.2s}.wv i:nth-child(4){animation-delay:.3s}
.wv i:nth-child(5){animation-delay:.4s}.wv i:nth-child(6){animation-delay:.5s}.wv i:nth-child(7){animation-delay:.6s}
.wv i:nth-child(8){animation-delay:.7s}.wv i:nth-child(9){animation-delay:.8s}.wv i:nth-child(10){animation-delay:.9s}
.wv i:nth-child(11){animation-delay:1s}.wv i:nth-child(12){animation-delay:1.1s}
@keyframes wvB{0%,100%{transform:scaleY(.25);}50%{transform:scaleY(1);}}
.note-out{margin-top:13px;padding:12px 13px;border-radius:12px;background:rgba(255,255,255,.12);border:1px solid rgba(255,255,255,.22);}
.note-out .nh{display:flex;align-items:center;gap:7px;font-family:var(--mono);font-size:9.5px;font-weight:700;letter-spacing:.07em;text-transform:uppercase;color:#bfeae6;margin-bottom:8px;}
.note-out .nh .ico{width:13px;height:13px;}
.nl{height:5px;border-radius:3px;background:rgba(255,255,255,.5);opacity:.32;margin-bottom:6px;transform-origin:left center;transform:scaleX(0);animation:nlWrite 4.4s ease-in-out infinite;}
.nl:nth-child(2){width:92%;animation-delay:.2s}.nl:nth-child(3){width:74%;animation-delay:.5s}.nl:nth-child(4){width:84%;animation-delay:.8s;margin-bottom:0}
@keyframes nlWrite{0%{transform:scaleX(0);}18%,74%{transform:scaleX(1);}92%,100%{transform:scaleX(0);}}
.float{position:absolute;display:flex;align-items:center;gap:9px;background:var(--surface);border:1px solid var(--border);border-radius:12px;padding:9px 13px;box-shadow:var(--shadow);font-size:12.5px;font-weight:700;}
.float small{display:block;font-size:10.5px;font-weight:600;color:var(--muted);}
.float.f1{top:-16px;right:-8px;animation:fl 4.6s ease-in-out infinite;}.float.f2{bottom:-18px;left:-14px;animation:fl 5.2s ease-in-out .6s infinite;}
@keyframes fl{0%,100%{transform:translateY(0);}50%{transform:translateY(-7px);}}
.icon-badge{width:34px;height:34px;border-radius:10px;flex:none;display:flex;align-items:center;justify-content:center;background:var(--blue-050);color:var(--blue);border:1px solid color-mix(in srgb,var(--blue) 20%,transparent);}
.icon-badge .ico{width:18px;height:18px;}
.icon-badge.cyan{background:var(--cyan-050);color:var(--cyan);}
.icon-badge.green{background:var(--green-050);color:var(--green);}

.stats{background:var(--surface-2);border-bottom:1px solid var(--border);}
.stats-grid{display:grid;grid-template-columns:repeat(4,1fr);gap:20px;}
@media(max-width:800px){.stats-grid{grid-template-columns:repeat(2,1fr);gap:26px;}}
.stat{text-align:center;}
.stat .num{font-size:34px;font-weight:800;letter-spacing:-1px;color:var(--blue);line-height:1.1;}
.stat .lbl{font-size:12.5px;font-weight:600;color:var(--muted);margin-top:3px;}

.sec-head{max-width:660px;margin:0 auto 44px;text-align:center;}
.eyebrow{display:inline-block;font-family:var(--mono);font-size:10.5px;font-weight:700;letter-spacing:.1em;text-transform:uppercase;color:var(--blue);background:var(--blue-050);padding:5px 13px;border-radius:999px;margin-bottom:13px;}
.sec-head h2{font-size:clamp(1.6rem,3vw,2.2rem);color:var(--blue);}
.sec-head h2 .hl{color:var(--red);}
.sec-head p{margin-top:11px;font-size:14.5px;}

.grid-3{display:grid;grid-template-columns:repeat(3,1fr);gap:20px;}
@media(max-width:700px){.grid-3{grid-template-columns:1fr;}}
.card{position:relative;background:var(--surface);border:1px solid var(--border);border-radius:var(--r);padding:20px;box-shadow:var(--shadow-sm);overflow:hidden;transition:transform .22s ease,box-shadow .22s ease,border-color .22s ease;}
.card:hover{transform:translateY(-4px);box-shadow:var(--shadow);border-color:var(--red);}
.card h3{font-size:15px;margin:12px 0 6px;}
.card p{font-size:13px;line-height:1.55;}

.flow{display:grid;grid-template-columns:repeat(4,1fr);gap:18px;}
@media(max-width:900px){.flow{grid-template-columns:repeat(2,1fr);}}
@media(max-width:620px){.flow{grid-template-columns:1fr;}}
.fstep{position:relative;background:var(--surface);border:1px solid var(--border);border-radius:var(--r);padding:20px 18px;box-shadow:var(--shadow-sm);transition:transform .22s ease,box-shadow .22s ease;}
.fstep:hover{transform:translateY(-4px);box-shadow:var(--shadow);border-color:var(--blue);}
.fstep .num{position:absolute;top:14px;right:16px;font-family:var(--mono);font-size:11px;font-weight:700;color:var(--faint);}
.fdot{width:38px;height:38px;border-radius:11px;display:flex;align-items:center;justify-content:center;background:var(--blue);color:#fff;box-shadow:var(--shadow-sm);margin-bottom:13px;}
.fdot .ico{width:19px;height:19px;}
.fbody h4{font-size:14.5px;margin-bottom:5px;}
.fbody p{font-size:12.8px;line-height:1.55;}

.band-teal{background:#14504B;color:#fff;}
.band-teal .eyebrow{background:rgba(255,255,255,.15);color:#eafaf8;border:1px solid rgba(255,255,255,.28);}
.band-teal .sec-head h2{color:#ffffff;}
.band-teal .sec-head h2 .hl{color:#E74C3C;}
.band-teal .sec-head p{color:#d4ece8;}

@media (prefers-reduced-motion:reduce){
  .reveal{opacity:1;translate:0 0;transition:none;}
  .in .rec,.in .wv i,.in .nl,.in .float{animation:none;}
}
`;
