/** Render and manage eligible AutoTimer rules through the authenticated card. */
export class AutoTimerPanel {
  /** Retain the host card for localization, nodes and authenticated requests. */
  constructor(card) {
    this.card = card;
    this.busy = false;
    this.sequence = 0;
  }

  /** Build a static localized shell without receiver-provided HTML. */
  template() {
    /** Look up the host card's current language. */
    const t = (key) => this.card._t(key);
    return `<div class="section-heading"><h2>AutoTimer</h2>
      <button type="button" id="auto-refresh" data-icon="refresh">${t("refresh")}</button></div>
      <details class="help"><summary>${t("featureLimits")}</summary><p class="notice">${t("autoHelp")}</p></details>
      <p class="notice collection-status" role="status" id="auto-message"></p>
      <p class="notice" role="status" id="auto-action-message"></p>
      <details id="auto-create-section" hidden><summary>${t("ruleCreate")}</summary>
      <form id="auto-create" hidden>
        <label>${t("autoName")}<input id="auto-name" aria-label="${t("autoName")}" aria-describedby="auto-name-hint" maxlength="200" required><span id="auto-name-hint" class="auto-field-hint">${t("autoNameHint")}</span></label>
        <label>${t("autoMatch")}<input id="auto-match" aria-label="${t("autoMatch")}" aria-describedby="auto-match-hint" maxlength="200" required><span id="auto-match-hint" class="auto-field-hint">${t("autoMatchHint")}</span></label>
        <label id="auto-active-option" hidden><input id="auto-active" type="checkbox">${t("autoCreateActive")}</label>
        <button type="submit" data-icon="add">${t("autoCreate")}</button>
      </form></details>
      <div class="recordings-layout">
        <ul id="auto-rules"></ul>
        <aside id="auto-rules-detail" class="collection-side" aria-label="${t("autoDetails")}" aria-live="polite" hidden></aside>
      </div>`;
  }

  /** Bind the shell's refresh and rule creation controls. */
  bind() {
    this.card._node("auto-refresh").addEventListener("click", () => this.load());
    this.card._node("auto-create").addEventListener("submit", (event) => {
      event.preventDefault();
      this.manage({
        action: "create",
        name: this.card._node("auto-name").value.trim(),
        match: this.card._node("auto-match").value.trim(),
        enabled: this.card._node("auto-active").checked,
      });
    });
  }

  /** Fetch rules and discard responses for old card configurations or requests. */
  async load() {
    const card = this.card;
    const requestId = card._requestId;
    const sequence = ++this.sequence;
    card._node("auto-message").textContent = card._t("autoLoading");
    card._node("auto-create").hidden = true;
    card._node("auto-create-section").hidden = true;
    card._clearCollection("auto-rules");
    card._node("auto-rules").replaceChildren();
    try {
      const result = await card._hass.callWS({ type: "vuplus_manager/autotimer/list", entry_id: card._config.entry_id });
      if (requestId !== card._requestId || sequence !== this.sequence) return;
      if (!Array.isArray(result.rules)) throw new Error("Invalid AutoTimer response");
      card._node("auto-message").textContent = result.uncertain ? card._t("autoUncertain")
        : `${card._t("autoCount").replace("{count}", result.rules.length)} · API ${result.api_version || "?"}${
          result.compatible === false ? ` · ${card._t("autoUnsupported")}`
            : result.risk_acknowledged === false ? ` · ${card._t("autoRiskNotAccepted")}` : ""}`;
      const createAvailable = result.management_available || result.active_create_available;
      card._node("auto-create").hidden = !createAvailable || this.busy;
      card._node("auto-create-section").hidden = !createAvailable || this.busy;
      card._node("auto-active-option").hidden = !result.active_create_available;
      card._node("auto-active").checked = !result.management_available && !!result.active_create_available;
      card._node("auto-active").disabled = !result.management_available;
      for (const rule of result.rules) this.appendRule(rule);
    } catch (error) {
      if (requestId !== card._requestId || sequence !== this.sequence) return;
      card._clearCollection("auto-rules");
      card._node("auto-rules").replaceChildren();
      card._node("auto-create").hidden = true;
      card._node("auto-create-section").hidden = true;
      card._node("auto-message").textContent = card._t("autoUnavailable");
      console.error("Could not load AutoTimer rules", error);
    }
  }

  /** Insert path-free rule metadata and server-authorized actions. */
  appendRule(rule) {
    const card = this.card;
    const item = card._appendItem("auto-rules", rule.name, [`${card._t("autoMatch")}: ${rule.match}`], {
      label: rule.enabled ? card._t("autoEnabled") : card._t("autoDisabled"),
      state: rule.enabled ? "active" : "disabled",
    });
    const body = card._itemDetails(item);
    const criteria = document.createElement("p");
    const timeRange = rule.time_range;
    const timeSummary = timeRange?.status === "none" ? card._t("autoAnyTime")
      : timeRange?.status === "known" && typeof timeRange.start === "string" && typeof timeRange.end === "string"
        ? `${card._t("autoTimeRange")}: ${timeRange.start}–${timeRange.end}`
        : card._t("autoTimeUnknown");
    const channelFilters = rule.channel_filters;
    const channelSummary = Array.isArray(channelFilters)
      ? channelFilters.length
        ? channelFilters.map((filter) => {
          const label = filter.kind === "service" ? card._t("autoChannel") : card._t("autoBouquet");
          const name = filter.status === "resolved" && typeof filter.name === "string" && filter.name
            ? filter.name
            : filter.status === "lookup_unavailable" ? card._t("autoChannelLookupUnavailable")
              : filter.status === "missing_reference" ? card._t("autoChannelReferenceMissing")
                : card._t("autoChannelUnknown");
          return `${label}: ${name}`;
        }).join(", ")
        : card._t("autoNoChannelFilters")
      : card._t("autoChannelsUnknown");
    criteria.textContent = [
      `${card._t("autoMatch")}: ${rule.match}`,
      timeSummary,
      `${card._t("autoServices")}: ${channelSummary}`,
      ...Object.entries(rule.criteria).map(([key, value]) => `${key}: ${value}`),
      ...rule.filters.map((filter) => `${filter.kind} (${filter.field}): ${filter.value}`),
      rule.has_other_settings ? card._t("autoOtherSettings") : "",
    ].filter(Boolean).join(" · ");
    body.append(criteria);
    if (rule.token && !this.busy) {
      if (rule.edit_available) {
        const nameLabel = document.createElement("label");
        nameLabel.textContent = card._t("autoName");
        const name = document.createElement("input");
        name.value = rule.name;
        name.maxLength = 200;
        name.setAttribute("aria-label", card._t("autoName"));
        name.setAttribute("aria-describedby", `auto-rule-name-hint-${rule.id}`);
        const nameHint = document.createElement("span");
        nameHint.className = "auto-field-hint";
        nameHint.id = `auto-rule-name-hint-${rule.id}`;
        nameHint.textContent = card._t("autoNameHint");
        nameLabel.append(name, nameHint);
        const matchLabel = document.createElement("label");
        matchLabel.textContent = card._t("autoMatch");
        const match = document.createElement("input");
        match.value = rule.match;
        match.maxLength = 200;
        match.setAttribute("aria-label", card._t("autoMatch"));
        match.setAttribute("aria-describedby", `auto-rule-match-hint-${rule.id}`);
        const matchHint = document.createElement("span");
        matchHint.className = "auto-field-hint";
        matchHint.id = `auto-rule-match-hint-${rule.id}`;
        matchHint.textContent = card._t("autoMatchHint");
        matchLabel.append(match, matchHint);
        const save = document.createElement("button");
        save.textContent = card._t("autoSave");
        save.setAttribute("data-icon", "save");
        save.addEventListener("click", () => this.manage({ action: "edit", token: rule.token, name: name.value.trim(), match: match.value.trim() }));
        body.append(nameLabel, matchLabel, save);
      }
      if (rule.toggle_available) {
        const toggle = document.createElement("button");
        toggle.textContent = card._t(rule.enabled ? "timerManageDisable" : "timerManageEnable");
        toggle.setAttribute("data-icon", rule.enabled ? "pause" : "play");
        toggle.addEventListener("click", () => this.manage(
          { action: "toggle", token: rule.token }, rule.name,
          rule.enabled ? "autoActiondisable" : "autoActionenable",
        ));
        body.append(toggle);
      }
      if (rule.delete_available) {
        const remove = document.createElement("button");
        card._layout.appendDeleteIcon(remove, card._t("timerManageDelete"));
        remove.addEventListener("click", () => this.manage({ action: "delete", token: rule.token }, rule.name));
        remove.className = "danger";
        body.append(remove);
      }
    }
    if (!rule.edit_available && rule.has_other_settings) {
      const note = document.createElement("p");
      note.textContent = card._t("autoEditUnavailable");
      body.append(note);
    }
  }

  /** Confirm one mutation and reload the authoritative rule list. */
  async manage(request, title = request.name, actionKey = request.enabled ? "autoActioncreateActive" : `autoAction${request.action}`) {
    const card = this.card;
    if (this.busy || !window.confirm(card._t("autoConfirm").replace("{action}", card._t(actionKey)).replace("{title}", title))) return;
    const requestId = card._requestId;
    this.busy = true;
    card._node("auto-action-message").textContent = card._t("timerActionBusy");
    card._setActionNotice(card._t("timerActionBusy"));
    card._node("auto-create").hidden = true;
    card._node("auto-create-section").hidden = true;
    let message;
    try {
      await card._hass.callWS({ ...request, type: "vuplus_manager/autotimer/manage", entry_id: card._config.entry_id, confirm: true });
      message = card._t("autoDone");
    } catch (error) {
      message = error.code === "autotimer_uncertain" ? card._t("autoUncertain") : card._t("autoFailed");
      console.error("Could not change AutoTimer rule", error);
    } finally {
      this.busy = false;
    }
    if (requestId !== card._requestId) return;
    await this.load();
    if (requestId === card._requestId) {
      card._node("auto-action-message").textContent = message;
      card._setActionNotice(message);
    }
  }
}
