/** Manage accessible card navigation and the on-demand manual timer dialog. */
export class CardLayout {
  /** Keep view selection local to this card without browser storage. */
  constructor(card) {
    this.card = card;
    this.active = "epg";
    this.epgMode = "program";
  }

  /** Style the card with Home Assistant theme variables and mobile touch targets. */
  styles() {
    return `<style>
      ${buttonIconStyles()}
      :host { display: block; container-type: inline-size; color: var(--primary-text-color, #212121); -webkit-user-select: text; user-select: text; --manager-muted: var(--secondary-text-color, #727272); --manager-border: var(--divider-color, #ddd); }
      * { box-sizing: border-box; }
      [hidden] { display: none !important; }
      ha-card { border-radius: var(--ha-card-border-radius, 16px); overflow: hidden; }
      .content { padding: 24px; }
      .toolbar, .section-heading, .dialog-heading { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
      .toolbar { align-items: flex-start; margin-bottom: 24px; }
      .toolbar > div { min-width: 0; }
      h1 { font-size: 1.35rem; font-weight: 600; letter-spacing: -.02em; margin: 0 0 8px; }
      h2 { font-size: 1.1rem; margin: 0; }
      h3 { font-size: 1rem; margin: 0 0 12px; }
      .toolbar .notice { margin: 0; font-size: .85rem; }
      .icon { width: 22px; height: 22px; flex: none; vertical-align: middle; }
      .tabs { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 0; border-bottom: 1px solid var(--manager-border); margin-bottom: 24px; }
      .tabs button { display: flex; align-items: center; justify-content: center; gap: 10px; min-width: 0; min-height: 58px; border: 0; border-bottom: 3px solid transparent; border-radius: 0; background: transparent; color: var(--manager-muted); }
      .tabs button[aria-selected="true"] { color: var(--primary-color, #03a9f4); border-bottom-color: var(--primary-color, #03a9f4); font-weight: 600; }
      .modes { display: flex; flex-wrap: wrap; gap: 4px; width: fit-content; max-width: 100%; padding: 4px; border: 1px solid var(--manager-border); border-radius: 12px; margin-bottom: 20px; }
      .modes button { border-color: transparent; background: transparent; color: var(--manager-muted); }
      .modes button[aria-selected="true"] { color: var(--primary-color, #03a9f4); border-color: var(--manager-border); background: var(--secondary-background-color, #f3f5f7); font-weight: 600; }
      .section-heading { margin-bottom: 16px; flex-wrap: wrap; }
      form, .filters { display: flex; flex-wrap: wrap; gap: 12px; align-items: end; min-width: 0; }
      .filters { margin-top: 12px; }
      #browse-form { padding: 16px; border: 1px solid var(--manager-border); border-radius: 12px; }
      label { display: flex; flex-direction: column; gap: 7px; color: var(--manager-muted); font-size: .85rem; min-width: 0; flex: 1 1 150px; }
      input, select, button { font: inherit; border: 1px solid var(--manager-border); border-radius: 9px; }
      input, select { background: var(--card-background-color, #fff); color: var(--primary-text-color, #212121); flex: 1 1 150px; min-width: 0; max-width: 100%; padding: 10px 12px; min-height: 44px; font-size: .95rem; }
      label input, label select { flex: initial; width: 100%; }
      button { display: inline-flex; align-items: center; justify-content: center; gap: 8px; min-height: 44px; max-width: 100%; padding: 9px 14px; cursor: pointer; color: inherit; background: transparent; }
      button:hover:not(:disabled), summary:hover { background: var(--secondary-background-color, #f3f5f7); }
      button:disabled { opacity: .5; cursor: default; }
      button.primary { background: var(--primary-color, #03a9f4); color: var(--text-primary-color, #fff); border-color: transparent; }
      button.primary:hover:not(:disabled) { filter: brightness(.92); }
      #manual-open { background: transparent; color: inherit; border-color: var(--manager-border); }
      button.danger { color: var(--error-color, #db4437); }
      :is(button, input, select, summary):focus-visible { outline: 2px solid var(--primary-color, #03a9f4); outline-offset: 3px; }
      .tabs button:focus-visible { outline-offset: -4px; }
      .search-input { display: flex; align-items: center; gap: 10px; flex: 1 1 220px; min-width: 0; color: var(--manager-muted); }
      .search-input input { width: 100%; }
      .notice { color: var(--manager-muted); line-height: 1.5; overflow-wrap: anywhere; }
      p[role="status"]:empty { display: none; }
      .collection-status { display: inline-block; border: 1px solid var(--manager-border); border-radius: 20px; padding: 4px 12px; margin: 16px 0; font-size: .85rem; }
      .help, #auto-create-section { border: 1px solid var(--manager-border); border-radius: 12px; padding: 0 14px; margin: 16px 0; font-size: .9rem; }
      summary { display: flex; align-items: center; justify-content: space-between; gap: 12px; cursor: pointer; padding: 12px 0; min-height: 44px; list-style: none; }
      summary::-webkit-details-marker { display: none; }
      summary::after { content: ""; flex: none; width: 8px; height: 8px; border-right: 2px solid var(--manager-muted); border-bottom: 2px solid var(--manager-muted); transform: rotate(45deg); margin: 0 5px 5px; }
      details[open] > summary::after { transform: rotate(225deg); margin-bottom: 0; }
      ul { list-style: none; padding: 0; margin: 0; }
      .item-row { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 6px 16px; border-top: 1px solid var(--manager-border); padding: 18px 0; overflow-wrap: anywhere; }
      .item-row.has-header-actions { grid-template-columns: minmax(0, 1fr) minmax(0, min(65%, 300px)); }
      .item-row > strong { grid-column: 1; align-self: center; min-width: 0; font-size: 1rem; font-weight: 600; line-height: 1.4; }
      .item-metadata { grid-column: 1 / -1; color: var(--manager-muted); font-size: .9rem; line-height: 1.6; min-width: 0; }
      .item-metadata span + span::before { content: " \\00b7\\0020"; white-space: pre; }
      .status-badge { grid-column: 2; grid-row: 1; align-self: start; border: 1px solid var(--manager-border); border-radius: 20px; color: var(--manager-muted); padding: 3px 10px; font-size: .8rem; line-height: 1.4; max-width: 220px; }
      .status-badge[data-state="active"] { color: var(--success-color, #2e7d32); color: color-mix(in srgb, var(--success-color, #2e7d32) 70%, var(--primary-text-color, #212121)); border-color: currentColor; }
      .status-badge[data-state="unknown"] { color: var(--primary-text-color, #212121); border-color: var(--warning-color, #b26a00); }
      .item-header-actions { grid-column: 2; grid-row: 1; align-self: start; display: flex; flex-wrap: wrap; align-items: center; justify-content: flex-end; gap: 8px; min-width: 0; }
      .item-row > details, .item-row > button { grid-column: 1 / -1; min-width: 0; }
      .item-row > button { justify-self: start; margin-top: 4px; }
      .item-row > details > summary { color: var(--manager-muted); font-size: .85rem; }
      .item-body { display: flex; flex-wrap: wrap; gap: 12px; align-items: end; padding: 12px; border: 1px solid var(--manager-border); border-radius: 10px; min-width: 0; }
      .item-body p, .item-body .notice { flex: 1 0 100%; margin: 0 0 8px; white-space: pre-wrap; }
      .recording-heading { justify-content: flex-start; align-items: center; margin-bottom: 0; }
      .recording-heading p { margin: 0; font-size: .85rem; }
      #recording-filters-toggle { margin-left: auto; }
      .recording-filter-indicator { color: var(--primary-color, #03a9f4); font-size: .7rem; }
      #recordings-form { align-items: center; gap: 10px; margin-top: 12px; }
      #recordings-form > select { flex: 0 1 auto; }
      .recording-search { display: flex; align-items: center; gap: 8px; flex: 1 1 220px; min-width: 0; padding-left: 12px; border: 1px solid var(--manager-border); border-radius: 9px; color: var(--manager-muted); background: var(--card-background-color, #fff); }
      .recording-search input { width: 100%; border: 0; background: transparent; }
      .recordings-layout { display: grid; grid-template-columns: minmax(0, 1fr); gap: 20px; margin-top: 20px; align-items: start; }
      .recording-day { color: var(--manager-muted); font-size: .8rem; font-weight: 600; padding: 14px 6px 6px; }
      .recording-item { border-bottom: 1px solid var(--manager-border); }
      button.recording-row { display: grid; grid-template-columns: 38px minmax(0, 1fr) auto; gap: 12px; width: 100%; padding: 10px 12px; text-align: left; border: 1px solid transparent; }
      button.recording-row[aria-pressed="true"] { background: color-mix(in srgb, var(--primary-color, #03a9f4) 14%, var(--card-background-color, #fff)); border-color: var(--primary-color, #03a9f4); }
      .recording-icon { width: 38px; height: 38px; display: grid; place-items: center; border-radius: 9px; background: var(--secondary-background-color, #f3f5f7); color: var(--manager-muted); }
      .recording-summary { display: flex; flex-direction: column; gap: 4px; min-width: 0; }
      .recording-summary strong { overflow-wrap: anywhere; }
      .recording-meta, .recording-preview { color: var(--manager-muted); font-size: .85rem; }
      .recording-preview { overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
      .recording-arrow { color: var(--manager-muted); font-size: 1.4rem; }
      .recording-detail { min-width: 0; padding: 20px; border: 1px solid var(--manager-border); border-radius: 14px; background: var(--card-background-color, #fff); overflow-wrap: anywhere; }
      .recording-detail h3 { color: var(--manager-muted); font-size: .8rem; text-transform: uppercase; letter-spacing: .04em; }
      .recording-detail-title { display: block; margin-bottom: 16px; font-size: 1.2rem; line-height: 1.3; }
      .recording-playback { margin: 16px 0; padding: 12px; border: 1px solid var(--manager-border); border-radius: 10px; }
      .recording-playback .notice { margin: 6px 0; }
      .recording-playback-actions { display: flex; gap: 4px; flex-wrap: wrap; }
      .recording-playback-actions button { width: 44px; height: 44px; padding: 0; }
      .recording-playback-actions button[hidden] { display: none; }
      .recording-fact { display: flex; justify-content: space-between; gap: 12px; margin: 8px 0; font-size: .9rem; }
      .recording-fact span:first-child { color: var(--manager-muted); }
      .recording-fact span:last-child { text-align: right; }
      .recording-description { white-space: pre-wrap; border-top: 1px solid var(--manager-border); padding-top: 14px; }
      .detail-description { width: 100%; margin-top: 18px; }
      .detail-description p { margin: 8px 0; white-space: pre-wrap; line-height: 1.55; }
      .detail-description p[data-collapsed="true"] { display: -webkit-box; -webkit-line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden; }
      button.detail-description-toggle { display: inline-block; min-height: 36px; border: 0; padding: 4px 0; color: var(--primary-color, #03a9f4); background: transparent; }
      .recording-detail button.danger { width: 100%; }
      .recording-delete-hint { font-size: .8rem; margin-bottom: 0; }
      .recording-inline-detail { margin: 0 0 10px; }
      #recording-detail { display: none; }
      .collection-detail { margin: 0 0 10px; }
      .collection-detail .item-body { border: 1px solid var(--manager-border); border-radius: 12px; padding: 14px; background: var(--secondary-background-color, #f3f5f7); }
      .collection-detail .item-body > label, .collection-detail .item-body > input { flex: 1 0 100%; }
      .auto-field-hint { font-size: .78rem; line-height: 1.4; }
      .collection-detail .item-header-actions { display: flex; flex: 1 0 100%; order: 10; }
      .collection-side { display: none; min-width: 0; }
      .collection-status-badge { border: 1px solid currentColor; border-radius: 20px; padding: 3px 8px; color: var(--manager-muted); font-size: .8rem; }
      .collection-status-badge[data-state="active"] { color: var(--success-color, #2e7d32); }
      .collection-status-badge[data-state="unknown"] { color: var(--warning-color, #b26a00); }
      .collection-status-icon { display: none; }
      .collection-status-note { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); white-space: nowrap; }
      .timeline-scroll { overflow-x: auto; max-width: 100%; min-width: 0; border-top: 1px solid var(--manager-border); }
      .program-legend { margin: 12px 0; font-size: .8rem; }
      .timeline-scroll:focus-visible { outline: 2px solid var(--primary-color, #03a9f4); outline-offset: -2px; }
      .timeline-header, .program-row { display: flex; width: max-content; min-width: 100%; }
      .timeline-label, .program-service { position: sticky; left: 0; z-index: 4; flex: 0 0 150px; width: 150px; padding: 8px 10px; background: var(--card-background-color, #fff); border-right: 1px solid var(--manager-border); overflow-wrap: anywhere; }
      .timeline-label { color: var(--manager-muted); font-size: .85rem; }
      .timeline-axis { position: relative; flex: none; min-width: calc(100% - 150px); height: 40px; border-bottom: 1px solid var(--manager-border); color: var(--manager-muted); font-size: .8rem; }
      .timeline-tick { position: absolute; bottom: 8px; padding-left: 5px; border-left: 1px solid var(--manager-border); white-space: nowrap; }
      .program-row { border-bottom: 1px solid var(--manager-border); }
      .program-service { display: flex; align-items: center; gap: 4px; }
      .program-service-link { min-width: 0; color: inherit; font-size: .9rem; font-weight: bold; text-decoration: none; }
      .program-service-link:hover { text-decoration: underline; }
      .program-service-link:focus-visible { outline: 2px solid var(--primary-color, #03a9f4); outline-offset: 3px; }
      .program-content { flex: none; min-width: calc(100% - 150px); }
      .program-track { position: relative; height: 52px; background: var(--secondary-background-color, #f3f5f7); }
      button.program-bar { position: absolute; top: 4px; height: 44px; min-height: 0; padding: 0 8px; display: block; overflow: hidden; white-space: nowrap; text-overflow: ellipsis; text-align: left; background: var(--card-background-color, #fff); color: var(--primary-text-color, #212121); border: 1px solid var(--divider-color, #ddd); border-radius: 5px; font-size: .8rem; }
      button.program-bar:hover { background: color-mix(in srgb, var(--primary-color, #03a9f4) 10%, var(--card-background-color, #fff)); }
      button.program-bar[data-current="true"] { background: color-mix(in srgb, var(--primary-color, #03a9f4) 25%, var(--card-background-color, #fff)); }
      button.program-bar[data-current="true"]:hover { background: color-mix(in srgb, var(--primary-color, #03a9f4) 35%, var(--card-background-color, #fff)); }
      button.program-bar[data-selected="true"] { z-index: 1; outline: 2px solid var(--primary-text-color, #212121); outline-offset: -2px; }
      button.program-bar:focus-visible { z-index: 3; outline-offset: -2px; }
      .program-recording { display: inline-block; margin-inline-end: 6px; padding: 2px 4px; border-radius: 4px; background: #b71c1c; color: #fff; font-size: .7rem; font-weight: 700; line-height: 1.2; }
      .program-recording[data-scheduled="true"] { background: #fff; color: #b71c1c; outline: 1px solid #b71c1c; outline-offset: -1px; }
      .program-bar-time { margin-inline-start: 8px; font-weight: normal; opacity: .8; }
      .timeline-now { position: absolute; top: 0; bottom: 0; width: 2px; z-index: 2; background: var(--warning-color, #e4a941); pointer-events: none; }
      .timeline-now-label { position: absolute; top: 0; transform: translateX(-50%); color: var(--primary-text-color, #212121); background: var(--warning-color, #e4a941); border-radius: 4px; padding: 1px 5px; font-size: .7rem; font-weight: 600; white-space: nowrap; pointer-events: none; z-index: 3; }
      #program-dialog { position: fixed; inset: 20px 24px 20px auto; transform: none; margin: 0; width: min(440px, calc(100vw - 32px)); height: calc(100dvh - 40px); max-width: none; max-height: calc(100dvh - 40px); overflow: hidden; }
      #program-dialog[open] { display: flex; flex-direction: column; }
      #program-dialog::backdrop { background: rgb(0 0 0 / 35%); }
      .program-dialog-heading { flex: none; margin: -20px -20px 20px; padding: 20px; border-bottom: 1px solid var(--manager-border); }
      .program-dialog-heading h2 { font-size: 1rem; }
      .program-dialog-eyebrow { margin-bottom: 5px; color: var(--manager-muted); font-size: .75rem; text-transform: uppercase; }
      #program-dialog-close { flex: none; width: 44px; height: 44px; padding: 0; border: 0; color: var(--manager-muted); }
      #program-dialog-body { display: grid; gap: 14px; min-height: 0; overflow-y: auto; }
      #program-dialog[data-single="true"] #program-dialog-body { display: flex; flex: 1 1 auto; flex-direction: column; }
      #program-dialog[data-single="true"] .program-card { flex: 1 0 auto; }
      .program-card { display: flex; flex-direction: column; align-items: stretch; gap: 6px; min-width: 0; overflow-wrap: anywhere; }
      .program-card > strong { font-size: 1.35rem; line-height: 1.25; }
      .program-card + .program-card { border-top: 1px solid var(--manager-border); padding-top: 14px; }
      .program-kind, .program-time, .program-candidate { color: var(--manager-muted); font-size: .8rem; }
      .program-card[data-selected="true"] > .program-kind { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); white-space: nowrap; }
      .program-card p { margin: 4px 0; white-space: pre-wrap; }
      .receiver-program-controls { display: grid; gap: 8px; padding: 14px; margin: 10px 0; border: 1px solid var(--manager-border); border-radius: 10px; }
      .receiver-program-controls > strong { font-size: .85rem; }
      .receiver-program-controls > .notice { font-size: .8rem; }
      .receiver-program-controls > .notice:empty { display: none; }
      .receiver-panel { display: flex; align-items: center; justify-content: space-between; gap: 16px; padding: 14px 16px; margin: 16px 0; border: 1px solid var(--manager-border); border-radius: 10px; }
      .receiver-panel[hidden] { display: none; }
      .receiver-panel .notice { margin: 4px 0 0; }
      .timer-control { font-size: .8rem; line-height: 1.3; }
      button.timer-control { min-height: 44px; padding: 5px 9px; }
      button.timer-control[data-action="create"] { color: var(--primary-color, #03a9f4); border-color: currentColor; }
      button.timer-control[data-action="delete"] { color: var(--error-color, #b71c1c); border-color: currentColor; }
      .program-card[data-selected="true"] > button.timer-control { position: sticky; bottom: 0; width: 100%; max-width: none; min-height: 46px; margin-top: auto; padding: 12px 16px; border: 0; border-radius: 8px; background: var(--primary-color, #03a9f4); color: var(--text-primary-color, #fff); font-size: .875rem; font-weight: 700; z-index: 1; }
      .program-card[data-selected="true"] > button.timer-control[data-action="delete"] { background: var(--error-color, #b71c1c); color: #fff; }
      .program-card[data-selected="true"] > button.timer-control:hover:not(:disabled) { filter: brightness(.92); }
      .item-row > .timer-control { grid-column: 2; grid-row: 1; margin: 0; align-self: start; justify-self: end; }
      .pages { display: flex; justify-content: space-between; gap: 8px; border-top: 1px solid var(--manager-border); padding-top: 16px; margin-top: 8px; }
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
      #status::before { content: ""; display: inline-block; width: 8px; height: 8px; border-radius: 50%; background: var(--manager-muted); margin-inline-end: 7px; }
      #status[data-loading="false"][data-stale="false"]::before { background: var(--success-color, #2e7d32); }
      #status[data-loading="false"][data-stale="true"] { color: var(--error-color, #db4437); font-weight: 600; }
      #status[data-loading="false"][data-stale="true"]::before { background: currentColor; }
      @container (min-width: 560px) {
        .tabs { grid-template-columns: repeat(4, minmax(0, 1fr)); }
      }
      @container (min-width: 850px) {
        .recordings-layout { grid-template-columns: minmax(0, 1fr) minmax(300px, 400px); }
        #recording-detail { display: block; }
        .recording-inline-detail { display: none; }
        .collection-side { display: block; }
        .collection-side .collection-detail { margin: 0; }
      }
      @container (max-width: 420px) {
        .content { padding: 16px; }
        .toolbar { gap: 8px; }
        #refresh { padding: 9px 10px; }
        #refresh .icon { display: none; }
        .tabs button { gap: 7px; padding-inline: 8px; }
        .status-badge { max-width: 140px; }
        .item-row.has-header-actions { grid-template-columns: minmax(0, 1fr) minmax(0, 55%); }
        .filters > *, form > label { flex-basis: 100%; }
        .item-body > button { flex: 1 1 120px; }
      }
      @container (max-width: 560px) {
        .collection-status-badge { border: 0; padding: 0; }
        .collection-status-icon { display: flex; }
        .collection-status-label { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); white-space: nowrap; }
      }
      @media (max-width: 600px) {
        #program-dialog { inset: auto 0 0; width: 100%; height: auto; max-height: 85dvh; border-radius: 14px 14px 0 0; }
      }
    </style>`;
  }

  /** Draw small decorative icons without external images or icon libraries. */
  icon(name) {
    const shapes = {
      epg: '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M7 9h3m4 0h3M7 13h3m4 0h3M9 22h6"/>',
      timers: '<circle cx="12" cy="13" r="8"/><path d="M12 9v4l3 2M9 2h6m-3 0v3m6 1 2-2"/>',
      recordings: '<path d="M3 7V5a2 2 0 0 1 2-2h5l2 3h7a2 2 0 0 1 2 2v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7Z"/><path d="M8 12h8m-8 4h5"/>',
      autotimer: '<path d="M20 9a8 8 0 0 0-14-3L3 9m0-6v6h6M4 15a8 8 0 0 0 14 3l3-3m0 6v-6h-6"/>',
      statusActive: '<circle cx="12" cy="12" r="9"/><path d="m8 12 3 3 5-6"/>',
      statusDisabled: '<circle cx="12" cy="12" r="9"/><path d="M10 8v8m4-8v8"/>',
      statusUnknown: '<circle cx="12" cy="12" r="9"/><path d="M9.5 9a2.5 2.5 0 1 1 4 2c-1 .7-1.5 1.2-1.5 2.5M12 17h.01"/>',
      refresh: '<path d="M20 9a8 8 0 1 0 0 6M20 3v6h-6"/>',
      search: '<circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 5 5"/>',
      filter: '<path d="M3 4h18l-7 8v7l-4 2v-9L3 4Z"/>',
      add: '<path d="M12 5v14M5 12h14"/>',
      close: '<path d="M5 5l14 14M19 5 5 19"/>',
      play: '<path d="M8 5v14l11-7Z"/>',
      pause: '<path d="M9 5v14M15 5v14"/>',
      stop: '<rect x="6" y="6" width="12" height="12" rx="1"/>',
      television: '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M8 22h8m-4-3v3"/>',
      power: '<path d="M12 2v10M6.3 5.3a8 8 0 1 0 11.4 0"/>',
      previous: '<path d="m15 5-7 7 7 7"/>',
      next: '<path d="m9 5 7 7-7 7"/>',
      edit: '<path d="m4 20 4-.8L20 7l-3-3L4.8 16.2 4 20Z"/>',
      save: '<path d="M5 3h12l3 3v15H4V3h1Zm3 0v6h8V3M8 21v-8h8v8"/>',
      delete: '<path d="M3 6h18M8 6V4h8v2M5 6l1 14h12l1-14M10 10v6m4-6v6"/>',
      more: '<circle cx="5" cy="12" r="1"/><circle cx="12" cy="12" r="1"/><circle cx="19" cy="12" r="1"/>',
      expand: '<path d="m6 9 6 6 6-6"/>',
      collapse: '<path d="m6 15 6-6 6 6"/>',
    };
    return `<svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">${shapes[name]}</svg>`;
  }

  /** Append a decorative trash icon and a visible label to a delete button. */
  appendDeleteIcon(button, label) {
    const namespace = "http://www.w3.org/2000/svg";
    const icon = document.createElementNS(namespace, "svg");
    for (const [name, value] of Object.entries({
      class: "icon",
      viewBox: "0 0 24 24",
      fill: "none",
      stroke: "currentColor",
      "stroke-width": "1.8",
      "stroke-linecap": "round",
      "stroke-linejoin": "round",
      "aria-hidden": "true",
      focusable: "false",
    })) {
      icon.setAttribute(name, value);
    }
    const path = document.createElementNS(namespace, "path");
    path.setAttribute("d", "M3 6h18M8 6V4h8v2m-11 0 1 14h10l1-14M10 10v6m4-6v6");
    icon.append(path);
    const text = document.createElement("span");
    text.textContent = label;
    button.append(icon, text);
  }

  /** Render the four primary sections with linked ARIA tabs and panels. */
  navigation() {
    return `<div class="tabs" role="tablist" aria-label="${this.card._t("navigation")}">
      ${["epg", "timers", "recordings", "autotimer"].map((id) =>
        `<button type="button" role="tab" id="tab-${id}" aria-controls="panel-${id}">${this.icon(id)}<span>${id === "epg" ? "EPG" : id === "autotimer" ? "AutoTimer" : this.card._t(id)}</span></button>`).join("")}
    </div>`;
  }

  /** Render the EPG search/program switch without stacking both workflows. */
  epgNavigation() {
    return `<div class="modes" role="tablist" aria-label="${this.card._t("epgMode")}">
      <button type="button" role="tab" id="epg-tab-program" aria-controls="epg-panel-program" data-icon="epg">${this.card._t("epgBrowse")}</button>
      <button type="button" role="tab" id="epg-tab-search" aria-controls="epg-panel-search" data-icon="search">${this.card._t("epgSearch")}</button>
    </div>`;
  }

  /** Attach keyboard navigation and native dialog behavior to the current shell. */
  bind() {
    this.bindTabs(["epg", "timers", "recordings", "autotimer"], "tab-", (id, focus) => this.select(id, focus));
    this.bindTabs(["program", "search"], "epg-tab-", (id, focus) => this.selectEpg(id, focus));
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

/** Render decorative icons for buttons without changing their accessible names. */
export function buttonIconStyles() {
  const layout = new CardLayout(null);
  const names = ["epg", "timers", "autotimer", "refresh", "search", "add", "close",
    "play", "pause", "stop", "television", "power", "previous", "next", "edit",
    "save", "delete", "more", "expand", "collapse"];
  return `button[data-icon]::before { content: ""; display: inline-block; flex: none; width: 18px; height: 18px; margin-inline-end: 6px; vertical-align: middle; background: currentColor; mask: var(--button-icon) center / contain no-repeat; -webkit-mask: var(--button-icon) center / contain no-repeat; }
    ${names.map((name) => `button[data-icon="${name}"] { --button-icon: url("data:image/svg+xml,${encodeURIComponent(layout.icon(name).replace('<svg class="icon"', '<svg xmlns="http://www.w3.org/2000/svg"'))}"); }`).join("\n")}`;
}
