(() => {
  const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  // 1. Lightweight 3D perspective grid + ambient particles on background canvas
  const canvas = document.getElementById('bg-canvas');
  if (canvas && !reduced) {
    const ctx = canvas.getContext('2d');
    let w = 0, h = 0, dpr = Math.min(window.devicePixelRatio || 1, 2);
    let pointerX = 0, pointerY = 0, targetX = 0, targetY = 0;

    const resize = () => {
      w = window.innerWidth;
      h = window.innerHeight;
      canvas.width = w * dpr;
      canvas.height = h * dpr;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    };
    resize();
    window.addEventListener('resize', resize, { passive: true });
    window.addEventListener('pointermove', (e) => {
      targetX = (e.clientX / Math.max(w, 1) - 0.5) * 2;
      targetY = (e.clientY / Math.max(h, 1) - 0.5) * 2;
    }, { passive: true });

    const dots = Array.from({ length: 46 }, () => ({
      x: (Math.random() - 0.5) * 1.8,
      y: Math.random() * 1.1,
      z: Math.random() * 1.2 + 0.2,
      r: Math.random() * 1.6 + 0.6,
      amber: Math.random() > 0.45,
    }));

    let t = 0;
    const draw = () => {
      t += 0.004;
      pointerX += (targetX - pointerX) * 0.04;
      pointerY += (targetY - pointerY) * 0.04;
      ctx.clearRect(0, 0, w, h);

      const horizon = h * 0.56 + pointerY * 18;
      const cx = w * 0.5 - pointerX * 36;

      // Perspective horizon grid
      ctx.save();
      ctx.strokeStyle = 'rgba(244, 239, 234, 0.045)';
      ctx.lineWidth = 1;
      for (let i = -9; i <= 9; i++) {
        ctx.beginPath();
        ctx.moveTo(cx + i * 32, horizon);
        ctx.lineTo(cx + i * 240, h + 40);
        ctx.stroke();
      }
      const rows = 12;
      for (let r = 0; r < rows; r++) {
        const p = ((r / rows) + (t * 0.35 % (1 / rows)));
        const y = horizon + Math.pow(p, 2.25) * (h - horizon + 40);
        ctx.strokeStyle = `rgba(244, 239, 234, ${(p * 0.08).toFixed(3)})`;
        ctx.beginPath();
        ctx.moveTo(0, y);
        ctx.lineTo(w, y);
        ctx.stroke();
      }
      ctx.restore();

      // Subtle horizon glow line with gentle breathing pulse
      const glowPulse = 0.2 + Math.sin(t * 2.2) * 0.08;
      const grad = ctx.createLinearGradient(0, horizon, w, horizon);
      grad.addColorStop(0, 'rgba(77, 208, 225, 0)');
      grad.addColorStop(0.5, `rgba(245, 166, 35, ${glowPulse.toFixed(3)})`);
      grad.addColorStop(1, 'rgba(77, 208, 225, 0)');
      ctx.fillStyle = grad;
      ctx.fillRect(0, horizon - 1, w, 2);

      // Ambient radial depth glow behind hero
      const orb = ctx.createRadialGradient(cx, horizon - h * 0.08, 12, cx, horizon - h * 0.08, Math.max(w, h) * 0.42);
      orb.addColorStop(0, `rgba(245, 166, 35, ${(0.06 + Math.sin(t * 1.4) * 0.02).toFixed(3)})`);
      orb.addColorStop(0.45, 'rgba(77, 208, 225, 0.03)');
      orb.addColorStop(1, 'rgba(8, 9, 13, 0)');
      ctx.fillStyle = orb;
      ctx.fillRect(0, 0, w, h);

      // Ambient floating particles with parallax depth
      dots.forEach((d) => {
        const sx = cx + d.x * w * 0.55 / d.z + pointerX * (18 / d.z);
        const sy = (((d.y - t * 0.028 / d.z) % 1 + 1) % 1) * h * 0.88 + pointerY * (10 / d.z);
        const alpha = (0.16 + 0.16 / d.z).toFixed(3);
        ctx.beginPath();
        ctx.arc(sx, sy, d.r / d.z, 0, Math.PI * 2);
        ctx.fillStyle = d.amber ? `rgba(245, 166, 35, ${alpha})` : `rgba(77, 208, 225, ${alpha})`;
        ctx.fill();
      });

      requestAnimationFrame(draw);
    };
    requestAnimationFrame(draw);
  }

  // 2. Hero 3D stage mouse tilt + idle ambient breathing + scroll parallax
  const stage = document.getElementById('stage-3d');
  const stageWrap = document.querySelector('.stage-wrap');
  const auraAmber = document.querySelector('.aura--amber');
  const auraCyan = document.querySelector('.aura--cyan');
  if (stage && stageWrap && !reduced) {
    let rx = 4, ry = -8, hovering = false, scrollY = window.scrollY;
    let driftT = 0;

    const tick = () => {
      driftT += 0.012;
      const idleX = hovering ? 0 : Math.sin(driftT) * 2.2;
      const idleY = hovering ? 0 : Math.cos(driftT * 0.8) * 3.0;
      const isMobile = window.innerWidth < 768;
      const scrollTilt = Math.min(scrollY * 0.014, 10) * (isMobile ? 0.35 : 1);
      const scrollShift = Math.min(scrollY * (isMobile ? 0.03 : 0.06), 44);
      stage.style.transform = `translate3d(0, ${scrollShift.toFixed(1)}px, 0) rotateX(${(rx + idleX + scrollTilt).toFixed(2)}deg) rotateY(${(ry + idleY).toFixed(2)}deg)`;
      requestAnimationFrame(tick);
    };
    requestAnimationFrame(tick);

    stageWrap.addEventListener('pointermove', (e) => {
      hovering = true;
      const r = stageWrap.getBoundingClientRect();
      const px = (e.clientX - r.left) / r.width - 0.5;
      const py = (e.clientY - r.top) / r.height - 0.5;
      ry = px * 16;
      rx = -py * 12;
    });
    stageWrap.addEventListener('pointerleave', () => {
      hovering = false;
      rx = 4; ry = -8;
    });

    window.addEventListener('scroll', () => {
      scrollY = window.scrollY;
      const factor = window.innerWidth < 768 ? 0.05 : 0.12;
      if (auraAmber) auraAmber.style.transform = `translate3d(${(-scrollY * factor * 0.4).toFixed(1)}px, ${(scrollY * factor).toFixed(1)}px, 0)`;
      if (auraCyan) auraCyan.style.transform = `translate3d(${(scrollY * factor * 0.35).toFixed(1)}px, ${(-scrollY * factor * 0.7).toFixed(1)}px, 0)`;
    }, { passive: true });
  }

  // 2b. Scroll progress hairline
  const progressBar = document.getElementById('scroll-progress');
  if (progressBar) {
    const updateProgress = () => {
      const max = Math.max(document.documentElement.scrollHeight - window.innerHeight, 1);
      progressBar.style.transform = `scaleX(${Math.min(Math.max(window.scrollY / max, 0), 1).toFixed(4)})`;
    };
    updateProgress();
    window.addEventListener('scroll', updateProgress, { passive: true });
  }

  // 3. Subtle 3D tilt + cursor-tracked specular spotlight (fine pointers only for smooth mobile perf)
  const finePointer = window.matchMedia('(hover: hover) and (pointer: fine)').matches;
  const rigBase = document.querySelector('.rig-base');
  if (rigBase && stageWrap && !reduced && finePointer) {
    stageWrap.addEventListener('pointermove', (e) => {
      const r = rigBase.getBoundingClientRect();
      rigBase.style.setProperty('--mx', `${(((e.clientX - r.left) / Math.max(r.width, 1)) * 100).toFixed(1)}%`);
      rigBase.style.setProperty('--my', `${(((e.clientY - r.top) / Math.max(r.height, 1)) * 100).toFixed(1)}%`);
    }, { passive: true });
  }

  if (!reduced && finePointer) {
    document.querySelectorAll('.card-3d').forEach((card) => {
      card.addEventListener('pointermove', (e) => {
        const r = card.getBoundingClientRect();
        const px = (e.clientX - r.left) / r.width;
        const py = (e.clientY - r.top) / r.height;
        card.style.setProperty('--mx', `${(px * 100).toFixed(1)}%`);
        card.style.setProperty('--my', `${(py * 100).toFixed(1)}%`);
        card.style.transform = `perspective(900px) rotateX(${(-(py - 0.5) * 5).toFixed(2)}deg) rotateY(${((px - 0.5) * 6).toFixed(2)}deg) translateY(-3px)`;
      });
      card.addEventListener('pointerleave', () => {
        card.style.transform = '';
      });
    });
  }

  // 3b. Scroll-reveal choreography
  if (!reduced && 'IntersectionObserver' in window) {
    const targets = document.querySelectorAll('.section .section-head, .steps-grid, .use-grid, .arch-grid, .safety-grid, .fixes-grid, .cta-card');
    const io = new IntersectionObserver((entries) => {
      entries.forEach((entry) => {
        if (entry.isIntersecting) {
          entry.target.classList.add('is-visible');
          io.unobserve(entry.target);
        }
      });
    }, { threshold: 0.12 });
    targets.forEach((el) => {
      el.classList.add('reveal');
      io.observe(el);
    });
  }

  // 4. Interactive Hero Demo Simulator
  const demos = {
    notepad: {
      prompt: 'Open Notepad and type hello',
      badge: 'ui automation',
      chip: 'turbo',
      steps: [
        ['redact', 'Password fields, blocked apps, and toasts masked', 'local'],
        ['open_app', 'Launched Notepad without hunting through menus', 'safe'],
        ['uia_set_value', 'Typed "hello" directly — cursor stayed yours', 'fast'],
      ],
    },
    start: {
      prompt: 'Show me where the Start button is',
      badge: 'guide overlay',
      chip: 'guide',
      steps: [
        ['redact', 'Screenshot scrubbed locally before model call', 'local'],
        ['locate', 'Matched Start button via Set-of-Marks badge', 'vision'],
        ['highlight', 'Drew click-through ring so you click it yourself', 'safe'],
      ],
    },
    downloads: {
      prompt: 'List the files in my Downloads folder',
      badge: 'native tool',
      chip: 'dry',
      steps: [
        ['route', 'Handled locally without capturing a screenshot', '0 img'],
        ['file_ops', 'Read ~/Downloads directory with safe allowlist', 'local'],
        ['reply', 'Returned sorted list — undoable if edited later', 'fast'],
      ],
    },
    youtube: {
      prompt: 'Open YouTube in my browser',
      badge: 'browser cdp',
      chip: 'turbo',
      steps: [
        ['route', 'Selected browser shortcut / optional CDP tab', 'fast'],
        ['open_url', 'Opened https://youtube.com in your default browser', 'safe'],
        ['verify', 'Ready to steer mid-run — just type a follow-up', 'live'],
      ],
    },
  };

  const promptEl = document.getElementById('sim-prompt');
  const traceEl = document.getElementById('sim-trace');
  const badgeEl = document.getElementById('sim-badge');
  const rigChips = document.querySelectorAll('.rig-chips .mini-chip');
  let typeTimer = null;
  let stepTimer = null;

  const runDemo = (key) => {
    const data = demos[key];
    if (!data || !promptEl || !traceEl) return;

    document.querySelectorAll('.demo-pill').forEach((b) => {
      b.classList.toggle('is-active', b.dataset.demo === key);
    });
    if (badgeEl) badgeEl.textContent = data.badge;
    rigChips.forEach((c) => c.classList.toggle('is-on', c.textContent.trim() === data.chip));

    clearInterval(typeTimer);
    clearInterval(stepTimer);
    if (reduced) {
      promptEl.textContent = data.prompt;
    } else {
      promptEl.textContent = '';
      let i = 0;
      typeTimer = setInterval(() => {
        i += 1;
        promptEl.textContent = data.prompt.slice(0, i);
        if (i >= data.prompt.length) clearInterval(typeTimer);
      }, 22);
    }

    traceEl.innerHTML = data.steps.map(([step, desc, tag], idx) => (
      `<li class="trace-step${idx === 0 ? ' is-active' : ''}"><code>${step}</code><span>${desc}</span><em>${tag}</em></li>`
    )).join('');

    let active = 0;
    const rows = Array.from(traceEl.querySelectorAll('.trace-step'));
    if (!reduced) {
      stepTimer = setInterval(() => {
        active = (active + 1) % rows.length;
        rows.forEach((r, idx) => r.classList.toggle('is-active', idx === active));
      }, 1700);
    }
  };

  document.querySelectorAll('[data-demo]').forEach((btn) => {
    btn.addEventListener('click', () => {
      runDemo(btn.dataset.demo);
      if (btn.classList.contains('try-item')) {
        document.getElementById('top')?.scrollIntoView({ behavior: reduced ? 'auto' : 'smooth' });
      }
    });
  });
  runDemo('notepad');

  // 5. Keycap press feedback
  const keyFeedback = document.getElementById('keycap-feedback');
  document.querySelectorAll('.keycap').forEach((k) => {
    k.addEventListener('click', () => {
      k.classList.add('is-pressed');
      setTimeout(() => k.classList.remove('is-pressed'), 160);
      if (keyFeedback) {
        keyFeedback.textContent = 'Command bar summoned — type plain English and hit Enter.';
      }
    });
  });

  // 6. Exploded 3D Architecture Stack
  const stack = document.getElementById('stack-3d');
  const toggleBtn = document.getElementById('toggle-explode');
  const archTitle = document.getElementById('arch-title');
  const archBody = document.getElementById('arch-body');
  const archFile = document.getElementById('arch-file');

  const layers = [
    {
      title: 'Zero-token playbooks & replay',
      body: 'Once a task succeeds, save it with /save <name> and run it again with /run <name> at zero token cost. If a button moves or redacted text appears, DeskPilot seamlessly falls back to the AI.',
      file: 'replay.py',
    },
    {
      title: 'Native tools, UIA & Browser CDP',
      body: 'Before ever guessing pixel coordinates, DeskPilot invokes Windows UI Automation patterns, safe Recycle-Bin file_ops with /undo, allowlisted shell_read, optional Playwright CDP, and stdio MCP servers.',
      file: 'capture.py · tools.py · browser_cdp.py · mcp_client.py',
    },
    {
      title: 'Smart model routing',
      body: 'Routine mid-run steps go to FAST_MODEL (cloud or local Ollama / LM Studio). The main MODEL only steps in on step 1, user steering, invalid replies, or stuck loops.',
      file: 'agent.py · core.py',
    },
    {
      title: 'Local privacy firewall',
      body: 'Password fields, blocked apps like 1Password or banking windows, and bottom-right Windows toast notifications are blacked out locally on the uploaded copy before anything leaves your PC.',
      file: 'privacy.py · safety.py',
    },
  ];

  const selectLayer = (idx) => {
    const info = layers[idx];
    if (!info) return;
    document.querySelectorAll('.layer').forEach((l) => l.classList.toggle('is-selected', Number(l.dataset.layer) === idx));
    document.querySelectorAll('[data-pick-layer]').forEach((b) => b.classList.toggle('is-active', Number(b.dataset.pickLayer) === idx));
    if (archTitle) archTitle.textContent = info.title;
    if (archBody) archBody.textContent = info.body;
    if (archFile) archFile.textContent = info.file;
  };

  document.querySelectorAll('.layer').forEach((el) => {
    el.addEventListener('click', () => selectLayer(Number(el.dataset.layer)));
  });
  document.querySelectorAll('[data-pick-layer]').forEach((btn) => {
    btn.addEventListener('click', () => selectLayer(Number(btn.dataset.pickLayer)));
  });
  if (toggleBtn && stack) {
    toggleBtn.addEventListener('click', () => {
      const exploded = stack.classList.toggle('is-exploded');
      toggleBtn.textContent = exploded ? 'Collapse stack' : 'Explode layers';
    });
  }

  // Interactive drag-to-orbit for the exploded 3D stack
  const stackScene = document.querySelector('.stack-scene');
  if (stackScene && stack && !reduced) {
    let dragging = false, startX = 0, startY = 0, rotX = 52, rotZ = -28;
    const applyOrbit = () => {
      const scale = stack.classList.contains('is-exploded') ? 0.95 : 1;
      stack.style.transform = `rotateX(${rotX.toFixed(1)}deg) rotateZ(${rotZ.toFixed(1)}deg) scale(${scale})`;
    };
    stackScene.addEventListener('pointerdown', (e) => {
      dragging = true;
      startX = e.clientX;
      startY = e.clientY;
      stack.style.transition = 'none';
    });
    window.addEventListener('pointermove', (e) => {
      if (!dragging) return;
      rotZ -= (e.clientX - startX) * 0.25;
      rotX = Math.max(24, Math.min(72, rotX - (e.clientY - startY) * 0.18));
      startX = e.clientX;
      startY = e.clientY;
      applyOrbit();
    });
    window.addEventListener('pointerup', () => {
      if (!dragging) return;
      dragging = false;
      stack.style.transition = '';
    });
  }
  selectLayer(3);

  // 7. Mode Chip Dock
  const modes = {
    turbo: { cmd: '/turbo', desc: 'Moves faster with shorter pauses between actions.' },
    guide: { cmd: '/guide', desc: 'Only highlights where to click on screen so you do it yourself.' },
    dry: { cmd: '/dry', desc: 'Practice mode — shows what DeskPilot would do without touching anything.' },
    tts: { cmd: '/tts', desc: 'Reads short progress updates out loud using Windows SAPI.' },
    watch: { cmd: '/watch', desc: 'Watches local new_file or window_title rules in triggers.json (0 tokens while idle).' },
    live: { cmd: '/live', desc: 'Optional Gemini 4 Live WebSocket mode using GEMINI_API_KEY / gemini-4-live.' },
  };
  const dockCmd = document.getElementById('dock-cmd');
  const dockDesc = document.getElementById('dock-desc');
  document.querySelectorAll('[data-mode]').forEach((chip) => {
    chip.addEventListener('click', () => {
      const m = modes[chip.dataset.mode];
      if (!m) return;
      document.querySelectorAll('[data-mode]').forEach((c) => c.classList.toggle('is-active', c === chip));
      if (dockCmd) dockCmd.textContent = m.cmd;
      if (dockDesc) dockDesc.textContent = m.desc;
    });
  });

  // 8. Complete Slash Command Grid + Filter + Copy
  const commands = [
    ['/settings', 'Open setup & settings popup (keys, shortcut)'],
    ['/new', 'Start a fresh task and reset context'],
    ['/stop', 'Stop the current run immediately'],
    ['/pause', 'Pause or resume mid-run'],
    ['/clear', 'Clear the command bar history'],
    ['/guide', 'Toggle highlight-only guidance mode'],
    ['/turbo', 'Toggle faster pacing with shorter pauses'],
    ['/dry', 'Toggle practice mode (no clicks or typing)'],
    ['/tts', 'Toggle spoken progress updates'],
    ['/watch', 'Toggle local triggers.json watcher'],
    ['/live', 'Toggle Gemini 4 Live WebSocket mode'],
    ['/undo', 'Revert the last file move or edit'],
    ['/triggers', 'Reload triggers.json rules'],
    ['/save <name>', 'Save the last task as a $0 playbook'],
    ['/run <name>', 'Replay saved playbook at zero tokens'],
    ['/run-ai <name>', 'Run saved playbook using AI directly'],
  ];
  const cmdGrid = document.getElementById('cmd-grid');
  const cmdSearch = document.getElementById('cmd-search');
  const renderCommands = (filter = '') => {
    if (!cmdGrid) return;
    const q = filter.trim().toLowerCase();
    const list = commands.filter(([c, d]) => !q || c.toLowerCase().includes(q) || d.toLowerCase().includes(q));
    cmdGrid.innerHTML = list.map(([cmd, desc]) => (
      `<button type="button" class="cmd-card" data-copy-text="${cmd}" title="Click to copy ${cmd}"><code>${cmd}</code><span>${desc}</span></button>`
    )).join('') || '<p style="color:var(--muted)">No matching commands.</p>';

    cmdGrid.querySelectorAll('.cmd-card').forEach((card) => {
      card.addEventListener('click', async () => {
        const val = card.dataset.copyText;
        const codeEl = card.querySelector('code');
        try {
          await navigator.clipboard.writeText(val);
          if (codeEl) {
            codeEl.textContent = 'Copied!';
            setTimeout(() => { codeEl.textContent = val; }, 1100);
          }
        } catch {
          if (codeEl) {
            codeEl.textContent = val;
          }
        }
      });
    });
  };
  renderCommands();
  if (cmdSearch) cmdSearch.addEventListener('input', (e) => renderCommands(e.target.value));

  // 9. Accessible tabs
  document.querySelectorAll('[data-switch]').forEach((group) => {
    const tabs = Array.from(group.querySelectorAll('[role="tab"]'));
    const panels = tabs.map((t) => document.getElementById(t.getAttribute('aria-controls')));
    const activate = (next, focus = false) => {
      tabs.forEach((tab, i) => {
        const on = i === next;
        tab.setAttribute('aria-selected', String(on));
        tab.tabIndex = on ? 0 : -1;
        if (panels[i]) panels[i].hidden = !on;
      });
      if (focus) tabs[next].focus();
    };
    tabs.forEach((tab, i) => {
      tab.addEventListener('click', () => activate(i));
      tab.addEventListener('keydown', (e) => {
        if (e.key === 'ArrowRight') activate((i + 1) % tabs.length, true);
        if (e.key === 'ArrowLeft') activate((i - 1 + tabs.length) % tabs.length, true);
      });
    });
    activate(0);
  });

  // 10. Copy buttons for code blocks
  document.querySelectorAll('[data-copy]').forEach((btn) => {
    const target = document.getElementById(btn.dataset.copy);
    if (!target) return;
    const label = btn.textContent;
    btn.addEventListener('click', async () => {
      try {
        await navigator.clipboard.writeText(target.textContent);
        btn.textContent = 'Copied';
      } catch {
        btn.textContent = 'Copy failed';
      }
      setTimeout(() => { btn.textContent = label; }, 1500);
    });
  });
})();
