// Progressive enhancement: accessible tab switchers and clipboard copy buttons.
document.querySelectorAll('[data-switch]').forEach((group) => {
  const tabs = Array.from(group.querySelectorAll('[role="tab"]'));
  const panels = tabs.map((t) => document.getElementById(t.getAttribute('aria-controls')));

  const activate = (nextIndex, focusTab = false) => {
    tabs.forEach((tab, i) => {
      const on = i === nextIndex;
      tab.setAttribute('aria-selected', String(on));
      tab.tabIndex = on ? 0 : -1;
      if (panels[i]) panels[i].hidden = !on;
    });
    if (focusTab) tabs[nextIndex].focus();
  };

  tabs.forEach((tab, i) => {
    tab.addEventListener('click', () => activate(i));
    tab.addEventListener('keydown', (e) => {
      if (e.key === 'ArrowRight') activate((i + 1) % tabs.length, true);
      if (e.key === 'ArrowLeft') activate((i - 1 + tabs.length) % tabs.length, true);
    });
  });

  // Hide inactive panels only once JS is active so no-script shows everything cleanly.
  activate(0);
});

document.querySelectorAll('[data-copy]').forEach((btn) => {
  const target = document.getElementById(btn.dataset.copy);
  if (!target) return;
  const original = btn.textContent;
  btn.addEventListener('click', async () => {
    try {
      await navigator.clipboard.writeText(target.textContent);
      btn.textContent = 'copied';
      setTimeout(() => { btn.textContent = original; }, 1600);
    } catch {
      btn.textContent = 'copy failed';
      setTimeout(() => { btn.textContent = original; }, 1600);
    }
  });
});
