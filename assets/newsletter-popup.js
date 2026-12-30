// Email capture popup -- EXTRAIDO de script.js (H.1, 2026-08-23).
// Solo se necesita en /cuaderno/*, /recomendaciones/*, /universo/noveris/*
// y /clubes-de-lectura/*. Usa <dialog> nativo: el navegador gestiona la
// modalidad y el ciclo de Tab; este módulo solo decide apertura/cierre y
// devuelve el foco al elemento que lo tenía antes de abrir cuando procede.
//
// Triggers de producto: 70% de scroll, SIN temporizador de 30 s y exit-intent
// solo con (hover: hover) and (pointer: fine).
//
// Depende de scheduleTask/postNewsletter/isValidNewsletterEmail/
// installNewsletterHoneypot/honeypotValue/newsletterErrorMessage/IS_STAGING/
// STAGING_DISABLED_MESSAGE/_gcEvent, ya definidos por script.js, que se
// carga antes que este fichero.
(function () {
  const path = window.location.pathname.replace(/\/index\.html$/, "/");
  const channels = (() => {
    if (!path.startsWith('/recomendaciones/')) return null;
    try {
      const links = JSON.parse(document.querySelector('meta[name="reading-channels"]')?.content || 'null');
      return links && ['telegram','discord'].every(key => new URL(links[key]).protocol === 'https:') ? links : null;
    } catch { return null; }
  })();
  const DISMISSED_KEY = "nl-popup-ts";
  const SUBSCRIBED_KEY = "nl-subscribed";
  // "Ya pidió la suscripción desde este navegador": no afirma que haya confirmado el DOI
  // (eso lo decide Brevo), solo evita volver a pedirle el email cada semana.
  const REQUESTED_KEY = "nl-requested";
  const COOLDOWN = 7 * 24 * 60 * 60 * 1000;
  const REQUESTED_COOLDOWN = 180 * 24 * 60 * 60 * 1000;


  // localStorage access throws (SecurityError) with storage blocked entirely
  // -- some privacy settings, some enterprise policies -- unlike every other
  // localStorage/sessionStorage call site in this codebase (assistant.js,
  // assistant-widget.js, surprise-me.js, v1-shell.js), this one wasn't
  // guarded: confirmed live, it threw an uncaught page error and silently
  // disabled the popup for the rest of the session. Same fix as those.
  function safeGet(key) { try { return localStorage.getItem(key); } catch { return null; } }
  function safeSet(key, value) { try { localStorage.setItem(key, value); } catch {} }

  if (!channels && safeGet(SUBSCRIBED_KEY) === "1") return;
  const requestedTs = safeGet(REQUESTED_KEY);
  if (!channels && requestedTs && Date.now() - Number(requestedTs) < REQUESTED_COOLDOWN) return;
  const ts = safeGet(DISMISSED_KEY);
  if (ts && Date.now() - Number(ts) < COOLDOWN) return;

  function popupCopy() {
    if (channels) return {
      eyebrow: 'Al día en libros', title: 'Tu próxima lectura, más cerca',
      body: 'Recibe cada día en WhatsApp, Telegram o Discord los nuevos libros que incorporamos al catálogo y descubre lecturas para todos los gustos.'
    };
    if (path.startsWith("/universo/noveris/") || path.startsWith("/clubes-de-lectura/")) {
      return {
        eyebrow: "Primeros lectores de Noveris",
        title: "Sigue el universo de Noveris.",
        body: "Novedades sobre el universo de Noveris y avisos de nuevas firmas o lecturas. Un email cuando haya algo que valga la pena.",
        cta: "Suscribirme",
        okTitle: "Solicitud recibida",
        okBody: "Revisa tu correo para confirmar si aún no lo habías hecho."
      };
    }
    return {
      eyebrow: "Novedades de David Porto Díaz",
      title: "Sigue los próximos libros y artículos.",
      body: "Nuevas publicaciones, artículos, firmas y recursos para lectores. Solo cuando haya algo que contar.",
      cta: "Suscribirme",
      okTitle: "Solicitud recibida",
      okBody: "Revisa tu correo para confirmar si aún no lo habías hecho."
    };
  }

  let shown = false;
  let dialog = null;
  let returnFocus = null;

  function restoreFocus() {
    const target = returnFocus;
    returnFocus = null;
    if (target instanceof HTMLElement && target.isConnected) {
      target.focus({ preventScroll: true });
    }
  }

  function dismiss() {
    safeSet(DISMISSED_KEY, String(Date.now()));
    if (dialog?.open) dialog.close();
  }

  // El <dialog> nativo hace inerte el resto del documento, pero no garantiza
  // el ciclo de Tab en todos los motores: tras el último elemento, un Tab
  // puede mandar el foco a <body> antes de reciclar al primero. Trap manual.
  function trapTabCycle(d) {
    d.addEventListener("keydown", (event) => {
      if (event.key !== "Tab") return;
      const focusable = Array.from(
        d.querySelectorAll('a[href], button:not([disabled]), input:not([disabled])')
      ).filter((el) => el.offsetParent !== null);
      if (!focusable.length) return;
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    });
  }

  function wireDialog(d) {
    d.querySelector("#nl-popup-close").addEventListener("click", dismiss);
    d.querySelector("#nl-popup-skip").addEventListener("click", dismiss);
    d.addEventListener("click", (event) => {
      if (event.target === d) dismiss();
    });
    d.addEventListener("cancel", (event) => {
      event.preventDefault();
      dismiss();
    });
    d.addEventListener("close", () => {
      restoreFocus();
      d.remove();
      if (dialog === d) dialog = null;
    }, { once: true });

    trapTabCycle(d);
  }

  function buildDialog(copy) {
    const d = document.createElement("dialog");
    d.id = "nl-popup-dialog";
    d.setAttribute("aria-labelledby", "nl-popup-title");
    d.setAttribute("aria-describedby", "nl-popup-body");
    if (channels) {
      d.classList.add('reading-channels-popup');
      d.innerHTML = '<div id="nl-popup-panel"><button id="nl-popup-close" type="button" aria-label="Cerrar">&times;</button>'
        + '<p class="eyebrow">' + copy.eyebrow + '</p><h2 id="nl-popup-title">' + copy.title + '</h2>'
        + '<p id="nl-popup-body">' + copy.body + '</p><div class="reading-channel-actions"></div>'
        + '<p class="reading-channel-note">Puedes dejar de seguirnos cuando quieras.</p><button id="nl-popup-skip" type="button">Ahora no</button></div>';
      for (const [platform, href] of Object.entries(channels)) {
        const link = document.createElement('a'), label = 'Seguir en ' + ({ whatsapp: 'WhatsApp', telegram: 'Telegram' }[platform] || 'Discord');
        link.className = 'reading-channel-action reading-channel-action--' + platform;
        link.href = href; link.target = '_blank'; link.rel = 'noopener noreferrer';
        link.textContent = label; link.setAttribute('aria-label', label + ' (otra pestaña)');
        d.querySelector('.reading-channel-actions').append(link);
      }
      wireDialog(d); return d;
    }
    d.innerHTML =
      '<div id="nl-popup-panel">' +
      '<button id="nl-popup-close" type="button" aria-label="Cerrar">&times;</button>' +
      '<p class="eyebrow">' + copy.eyebrow + '</p>' +
      '<h2 id="nl-popup-title">' + copy.title + '</h2>' +
      '<p id="nl-popup-body">' + copy.body + '</p>' +
      '<form id="nl-popup-form" novalidate>' +
      '<label class="sr-only" for="nl-popup-email">Correo electrónico</label>' +
      '<input type="email" id="nl-popup-email" name="email" placeholder="tu@email.com" autocomplete="email" required />' +
      '<p class="nl-popup-consent">Al enviar tu email, aceptas la <a href="/privacidad">política de privacidad</a>.</p>' +
      '<button type="submit" class="button primary" id="nl-popup-submit">' + copy.cta + '</button>' +
      '<div aria-hidden="true" inert style="position:absolute;width:1px;height:1px;padding:0;overflow:hidden;clip:rect(0 0 0 0);clip-path:inset(50%);white-space:nowrap;border:0;"><input type="text" name="website" autocomplete="off" tabindex="-1" /></div>' +
      '<p id="nl-popup-status" role="status" aria-live="polite"></p>' +
      '</form>' +
      '<button id="nl-popup-skip" type="button">No, gracias</button>' +
      '</div>';

    wireDialog(d);

    installNewsletterHoneypot(d.querySelector("#nl-popup-form"));
    d.querySelector("#nl-popup-email").addEventListener("input", function () {
      if (!isValidNewsletterEmail(this.value)) return;
      this.removeAttribute("aria-invalid");
      this.removeAttribute("aria-errormessage");
      d.querySelector("#nl-popup-status").textContent = "";
    });
    d.querySelector("#nl-popup-form").addEventListener("submit", function (event) {
      event.preventDefault();
      scheduleTask(async function () {
        const emailEl = d.querySelector("#nl-popup-email");
        const statusEl = d.querySelector("#nl-popup-status");
        const submitBtn = d.querySelector("#nl-popup-submit");
        if (!emailEl || !statusEl || !submitBtn) return;
        if (submitBtn.dataset.submitting === "true") return;
        if (IS_STAGING) { statusEl.textContent = STAGING_DISABLED_MESSAGE; return; }
        if (!isValidNewsletterEmail(emailEl.value)) {
          statusEl.textContent = "Introduce un email válido.";
          emailEl.setAttribute("aria-invalid", "true");
          emailEl.setAttribute("aria-errormessage", "nl-popup-status");
          emailEl.focus({ preventScroll: true });
          return;
        }
        emailEl.removeAttribute("aria-invalid");
        emailEl.removeAttribute("aria-errormessage");
        statusEl.textContent = "";
        submitBtn.dataset.submitting = "true";
        submitBtn.disabled = true;
        submitBtn.textContent = "Enviando…";
        try {
          const result = await postNewsletter({
            email: emailEl.value.trim(),
            source: "popup",
            website: honeypotValue(d.querySelector("#nl-popup-form"))
          });
          const panel = d.querySelector("#nl-popup-panel");
          if (result.ok && result.state === "pending_confirmation") {
            // Keep the dialog's labelledby/describedby targets and close
            // controls alive. Replacing the whole panel left an unnamed modal
            // without any tabbable way out until a five-second timer expired.
            const title = panel.querySelector("#nl-popup-title");
            title.textContent = copy.okTitle;
            panel.querySelector("#nl-popup-body").textContent = copy.okBody;
            panel.querySelector(".eyebrow").hidden = true;
            panel.querySelector("#nl-popup-form").remove();
            panel.querySelector("#nl-popup-skip").textContent = "Cerrar";
            title.tabIndex = -1;
            title.focus({ preventScroll: true });
            safeSet(REQUESTED_KEY, String(Date.now()));
            _gcEvent("newsletter-pending-popup", "Newsletter DOI pendiente: popup");
          } else {
            throw new Error(result.code || "request_failed");
          }
        } catch (err) {
          statusEl.textContent = newsletterErrorMessage(err.message);
          delete submitBtn.dataset.submitting;
          submitBtn.disabled = false;
          submitBtn.textContent = copy.cta;
        }
      }, "user-blocking");
    });

    return d;
  }

  // Quien ya ha filtrado, buscado o pasado de página está eligiendo libro: el foco salta entonces al título del listado,
  // así que no basta con mirar dónde está. En esa visita el aviso no se abre por bajar la página (tapaba «Siguiente»).
  const CATALOGUE_CONTROLS = '[data-catalogue-filters], [data-catalogue-refine], [data-catalogue-views], .catalogue-pagination, [role="search"]';
  let usedCatalogue = false;
  for (const type of ["click", "change"]) {
    document.addEventListener(type, (event) => {
      if (event.target instanceof Element && event.target.closest(CATALOGUE_CONTROLS)) usedCatalogue = true;
    }, { capture: true, passive: true });
  }

  // Control de entrada, o dentro de filtros, buscador o paginación del catálogo: el usuario está operando ahí.
  function userIsInteracting() {
    const active = document.activeElement;
    if (!(active instanceof HTMLElement) || active === document.body) return false;
    if (active.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(active.tagName)) return true;
    return Boolean(active.closest(CATALOGUE_CONTROLS));
  }

  // La guía baja la página ella sola hasta el pie: ese desplazamiento no es de quien lee, y en esa visita no abre el aviso.
  let usedGuide = false;
  function guideIsOpen() {
    return document.documentElement.hasAttribute("data-guia-abierta");
  }

  function showPopup() {
    if (shown || dialog?.open) return false;
    // No apilar un segundo modal sobre Explorar, compra u otro <dialog> nativo.
    if (document.querySelector("dialog[open]")) return false;
    // Ni sobre la guía de la página: entre las dos no quedaba ningún botón que respondiera (29/12).
    if (guideIsOpen()) return false;

    // No robar el foco a quien está escribiendo o usando filtros, buscador o paginación (el modal salía al llegar al
    // final del listado y se llevaba el teclado). Los triggers siguen armados: volverá a intentarlo en el siguiente scroll.
    if (userIsInteracting()) return false;

    const active = document.activeElement;
    returnFocus = active instanceof HTMLElement && active !== document.body && active !== document.documentElement
      ? active
      : null;

    const copy = popupCopy();
    dialog = buildDialog(copy);
    document.body.appendChild(dialog);
    try {
      dialog.showModal();
    } catch {
      dialog.remove();
      dialog = null;
      returnFocus = null;
      return false;
    }

    shown = true;
    safeSet(DISMISSED_KEY, String(Date.now()));
    dialog.querySelector("#nl-popup-email")?.focus({ preventScroll: true });
    return true;
  }

  function onScroll() {
    if (guideIsOpen()) usedGuide = true;
    if (usedCatalogue || usedGuide) return;
    const ratio = window.scrollY / Math.max(1, document.documentElement.scrollHeight - window.innerHeight);
    if (ratio >= 0.7 && showPopup()) window.removeEventListener("scroll", onScroll);
  }
  window.addEventListener("scroll", onScroll, { passive: true });

  if (window.matchMedia("(hover: hover) and (pointer: fine)").matches) {
    function onLeave(event) {
      if (event.clientY <= 0 && showPopup()) document.removeEventListener("mouseleave", onLeave);
    }
    document.addEventListener("mouseleave", onLeave);
  }

  // Deliberadamente no hay trigger temporal de 30 s.
})();
