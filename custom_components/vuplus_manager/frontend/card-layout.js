/** Manage accessible card navigation and the on-demand manual timer dialog. */
export class CardLayout {
  /** Keep view selection local to this card without browser storage. */
  constructor(card) {
    this.card = card;
    this.active = "epg";
    this.epgMode = "search";
  }

  /** Style the card with Home Assistant theme variables and mobile touch targets. */
  styles() {
    return `<style>
      :host { display: block; container-type: inline-size; color: var(--primary-text-color, #212121); }
      * { box-sizing: border-box; }
      [hidden] { display: none !important; }
      .content { padding: 16px; }
      .toolbar, .section-heading, .dialog-heading { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
      .toolbar { align-items: flex-start; margin-bottom: 16px; }
      h1 { font-size: 1.2rem; margin: 0 0 4px; }
      h2 { font-size: 1.1rem; margin: 0; }
      h3 { font-size: 1rem; margin: 0 0 12px; }
      .toolbar .notice { margin: 0; font-size: .85rem; }
      .tabs { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 4px; margin-bottom: 20px; }
      .tabs button { border-color: transparent; background: transparent; }
      .tabs button[aria-selected="true"], .modes button[aria-selected="true"] { color: var(--primary-color, #03a9f4); background: var(--secondary-background-color, #f3f5f7); border-color: var(--primary-color, #03a9f4); font-weight: 600; }
      .modes { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 16px; }
      .section-heading { margin-bottom: 16px; flex-wrap: wrap; }
      form, .filters { display: flex; flex-wrap: wrap; gap: 10px; align-items: end; }
      .filters { margin-top: 10px; }
      label { display: flex; flex-direction: column; gap: 5px; font-size: .9rem; min-width: 0; flex: 1 1 150px; }
      input, select, button { font: inherit; border: 1px solid var(--divider-color, #ddd); border-radius: 8px; }
      input, select { background: var(--card-background-color, #fff); color: inherit; flex: 1 1 150px; min-width: 0; max-width: 100%; padding: 10px; min-height: 44px; }
      label input, label select { flex: initial; width: 100%; }
      button { min-height: 44px; padding: 9px 14px; cursor: pointer; color: inherit; background: var(--card-background-color, #fff); }
      button:disabled { opacity: .5; cursor: default; }
      button.primary { background: var(--primary-color, #03a9f4); color: var(--text-primary-color, #fff); border-color: transparent; }
      button.danger { color: var(--error-color, #db4437); }
      :is(button, input, select, summary):focus-visible { outline: 2px solid var(--primary-color, #03a9f4); outline-offset: 3px; }
      .notice { color: var(--secondary-text-color, #727272); line-height: 1.45; overflow-wrap: anywhere; }
      p[role="status"]:empty { display: none; }
      .help { margin: 12px 0; font-size: .9rem; }
      summary { cursor: pointer; padding: 10px 0; min-height: 44px; }
      ul { list-style: none; padding: 0; margin: 0; }
      li { border-top: 1px solid var(--divider-color, #ddd); padding: 14px 0; overflow-wrap: anywhere; }
      li strong { display: block; margin-bottom: 5px; }
      li > span { color: var(--secondary-text-color, #727272); font-size: .9rem; line-height: 1.6; }
      li > span + span::before { content: " \\00b7 "; white-space: pre; }
      .item-body { display: flex; flex-wrap: wrap; gap: 10px; align-items: end; padding: 4px 0; }
      .item-body p, .item-body .notice { flex: 1 0 100%; margin: 0 0 8px; white-space: pre-wrap; }
      .pages { display: flex; justify-content: space-between; gap: 8px; margin-top: 12px; }
      fieldset { border: 1px solid var(--divider-color, #ddd); border-radius: 8px; width: 100%; min-width: 0; margin: 0; }
      .weekdays { display: flex; flex-wrap: wrap; gap: 4px 12px; }
      .weekdays label { flex: 0 1 auto; flex-direction: row; align-items: center; min-height: 44px; }
      input[type="checkbox"] { width: 20px; height: 20px; min-height: 20px; flex: none; }
      dialog { color: inherit; background: var(--card-background-color, #fff); border: 1px solid var(--divider-color, #ddd); border-radius: 14px; padding: 20px; width: min(600px, calc(100vw - 24px)); max-height: calc(100dvh - 32px); overflow-y: auto; }
      dialog::backdrop { background: rgb(0 0 0 / 45%); }
      .dialog-heading { margin-bottom: 12px; }
      dialog form > .notice { flex-basis: 100%; margin: 0; }
      form > .repeat-options { flex: 1 0 100%; min-width: 0; }
      #manual-name { flex-basis: 100%; }
      #status[data-stale="true"] { color: var(--error-color, #db4437); font-weight: 600; }
      @container (min-width: 560px) {
        .tabs { grid-template-columns: repeat(4, minmax(0, 1fr)); }
      }
      @media (max-width: 420px) {
        .content { padding: 12px; }
        .tabs { grid-template-columns: repeat(2, minmax(0, 1fr)); }
        .toolbar { gap: 8px; }
        .filters > *, form > label { flex-basis: 100%; }
        .item-body > button { flex: 1 1 120px; }
      }
    </style>`;
  }

  /** Render the four primary sections with linked ARIA tabs and panels. */
  navigation() {
    return `<div class="tabs" role="tablist" aria-label="${this.card._t("navigation")}">
      ${["epg", "timers", "recordings", "autotimer"].map((id) =>
        `<button type="button" role="tab" id="tab-${id}" aria-controls="panel-${id}">${id === "epg" ? "EPG" : id === "autotimer" ? "AutoTimer" : this.card._t(id)}</button>`).join("")}
    </div>`;
  }

  /** Render the EPG search/program switch without stacking both workflows. */
  epgNavigation() {
    return `<div class="modes" role="tablist" aria-label="${this.card._t("epgMode")}">
      <button type="button" role="tab" id="epg-tab-search" aria-controls="epg-panel-search">${this.card._t("epgSearch")}</button>
      <button type="button" role="tab" id="epg-tab-program" aria-controls="epg-panel-program">${this.card._t("epgBrowse")}</button>
    </div>`;
  }

  /** Attach keyboard navigation and native dialog behavior to the current shell. */
  bind() {
    this.bindTabs(["epg", "timers", "recordings", "autotimer"], "tab-", (id, focus) => this.select(id, focus));
    this.bindTabs(["search", "program"], "epg-tab-", (id, focus) => this.selectEpg(id, focus));
    this.select(this.active);
    this.selectEpg(this.epgMode);
    this.card._node("manual-open").addEventListener("click", () => this.openManual());
    this.card._node("manual-close").addEventListener("click", () => this.closeManual());
    this.card._node("manual-dialog").addEventListener("keydown", (event) => {
      if (event.key === "Escape") {
        event.preventDefault();
        event.stopPropagation();
        this.closeManual();
      }
    });
    this.card._node("manual-dialog").addEventListener("close", () => {
      if (!this.card._node("manual-open").hidden) this.card._node("manual-open").focus();
    });
  }

  /** Support pointer selection and the standard roving-tab keyboard shortcuts. */
  bindTabs(ids, prefix, select) {
    ids.forEach((id, index) => {
      const tab = this.card._node(prefix + id);
      tab.addEventListener("click", () => select(id, false));
      tab.addEventListener("keydown", (event) => {
        let next;
        if (event.key === "ArrowRight") next = (index + 1) % ids.length;
        else if (event.key === "ArrowLeft") next = (index + ids.length - 1) % ids.length;
        else if (event.key === "Home") next = 0;
        else if (event.key === "End") next = ids.length - 1;
        else return;
        event.preventDefault();
        select(ids[next], true);
      });
    });
  }

  /** Reveal one primary panel without recreating forms, filters or loaded results. */
  select(id, focus = false) {
    this.active = id;
    this.updateTabs(["epg", "timers", "recordings", "autotimer"], "tab-", "panel-", id, focus);
  }

  /** Reveal only the selected EPG workflow while retaining its current input. */
  selectEpg(id, focus = false) {
    this.epgMode = id;
    this.updateTabs(["search", "program"], "epg-tab-", "epg-panel-", id, focus);
  }

  /** Synchronize panel visibility, focus order and screen-reader selection. */
  updateTabs(ids, tabPrefix, panelPrefix, selected, focus) {
    for (const id of ids) {
      const tab = this.card._node(tabPrefix + id);
      tab.setAttribute("aria-selected", String(id === selected));
      tab.tabIndex = id === selected ? 0 : -1;
      this.card._node(panelPrefix + id).hidden = id !== selected;
    }
    if (focus) this.card._node(tabPrefix + selected).focus();
  }

  /** Hide unavailable creation controls and dismiss a no-longer-authorized form. */
  setManualAvailable(available) {
    this.card._node("manual-open").hidden = !available;
    this.card._node("manual-open").disabled = this.card._timerBusy;
    this.card._node("manual-form").hidden = !available;
    this.card._node("manual-submit").disabled = this.card._timerBusy;
    if (!available) this.closeManual();
  }

  /** Open the native modal, which traps focus and supports Escape cancellation. */
  openManual() {
    const dialog = this.card._node("manual-dialog");
    if (this.card._node("manual-open").hidden || this.card._node("manual-open").disabled || dialog.open) return;
    this.card._node("manual-action-message").textContent = "";
    if (Array.from({ length: 7 }, (_, index) => this.card._node(`manual-day-${index}`).checked).some(Boolean)) {
      this.card._node("manual-repeat").open = true;
    }
    dialog.showModal();
  }

  /** Close without submitting or discarding the user's draft values. */
  closeManual() {
    const dialog = this.card._node("manual-dialog");
    if (dialog.open) dialog.close();
  }
}
