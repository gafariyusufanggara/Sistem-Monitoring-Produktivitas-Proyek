(() => {
  const selector = '.planning-group .kebab[aria-haspopup="menu"]';
  let active;

  function close(restoreFocus = false) {
    if (!active) return;
    const { trigger, menu } = active;
    active = null;
    menu.hidden = true;
    trigger.setAttribute('aria-expanded', 'false');
    if (restoreFocus) trigger.focus({ preventScroll: true });
  }

  function open(trigger, last = false) {
    close();
    const menu = trigger.nextElementSibling;
    if (!menu?.matches('[role="menu"]')) return;
    const items = [...menu.querySelectorAll('[role="menuitem"]:not(:disabled)')];
    if (!items.length) return;
    active = { trigger, menu, items };
    menu.classList.remove('is-above', 'is-left');
    menu.hidden = false;
    trigger.setAttribute('aria-expanded', 'true');
    const bounds = menu.getBoundingClientRect();
    const anchor = trigger.getBoundingClientRect();
    const viewport = document.documentElement;
    const gap = bounds.top - anchor.bottom;
    menu.classList.toggle('is-above', bounds.bottom > viewport.clientHeight && anchor.top >= bounds.height + gap);
    menu.classList.toggle('is-left', bounds.left < 0 && anchor.left + bounds.width <= viewport.clientWidth);
    items[last ? items.length - 1 : 0].focus({ preventScroll: true });
  }

  // Close before an item opens its dialog so native focus restoration lands on the trigger.
  document.addEventListener('click', (event) => {
    if (!(event.target instanceof Element)) return;
    const trigger = event.target.closest(selector);
    if (trigger) {
      if (active?.trigger === trigger) close(true);
      else open(trigger);
    } else if (active && active.menu.contains(event.target)) {
      if (event.target.closest('[role="menuitem"]:not(:disabled)')) close(true);
    } else close();
  }, true);

  document.addEventListener('focusin', (event) => {
    if (active && !active.menu.contains(event.target) && event.target !== active.trigger) close();
  });

  document.addEventListener('keydown', (event) => {
    if (!(event.target instanceof Element)) return;
    const { key, target } = event;
    const trigger = target.closest(selector);
    if (trigger && (key === 'ArrowDown' || key === 'ArrowUp')) {
      event.preventDefault();
      open(trigger, key === 'ArrowUp');
      return;
    }
    if (!active || !active.menu.contains(target)) return;
    if (key === 'Escape') {
      event.preventDefault();
      close(true);
      return;
    }
    if (key === 'Tab') {
      close(true);
      return;
    }
    const { items } = active;
    const index = items.indexOf(target);
    const next = {
      ArrowDown: (index + 1) % items.length,
      ArrowUp: (index + items.length - 1) % items.length,
      Home: 0,
      End: items.length - 1,
    }[key];
    if (Number.isInteger(next)) {
      event.preventDefault();
      items[next].focus();
    }
  });
  window.addEventListener('resize', () => close(active?.menu.contains(document.activeElement)));
})();
