/** Render a bounded, horizontally scrollable TV program timeline. */
export class ProgramTimeline {
  constructor(card) {
    this.card = card;
    this.nowMarkers = [];
    this.recordingBars = [];
    this.opener = null;
    this.movieLookups = [];
  }

  /** Bind the on-demand program details dialog to the current card shell. */
  bind() {
    this.nowMarkers = [];
    this.opener = null;
    const dialog = this.card._node("program-dialog");
    this.card._node("program-dialog-close").addEventListener("click", () => this.close());
    dialog.addEventListener("keydown", (event) => {
      if (event.key === "Escape") {
        event.preventDefault();
        event.stopPropagation();
        this.close();
      }
    });
    dialog.addEventListener("close", () => {
      if (dialog.open) return;
      this.clearMovieLookups();
      if (this.opener) {
        this.opener.setAttribute("data-selected", "false");
        if (this.opener.isConnected !== false) this.opener.focus();
      }
      this.opener = null;
    });
  }

  close() {
    const dialog = this.card._node("program-dialog");
    if (dialog.open) dialog.close();
  }

  /** Invalidate pending movie lookups when the selected program changes. */
  clearMovieLookups() {
    for (const info of this.movieLookups) info.cancel();
    this.movieLookups = [];
  }

  /** Render a shared time scale and one compact row per selected service. */
  render(rows, start, end, available, stale) {
    this.close();
    this.nowMarkers = [];
    this.recordingBars = [];
    this.start = start;
    this.end = end;
    const axis = this.card._node("browse-axis");
    const list = this.card._node("browse-events");
    const width = Math.max(200, (end - start) / 3600 * 200);
    axis.replaceChildren();
    axis.style.width = `${width}px`;
    list.replaceChildren();
    const formatter = this.card._dateFormatter("tick");
    const step = end - start <= 7200 ? 1800 : 7200;
    for (let timestamp = start; timestamp < end; timestamp += step) {
      const tick = document.createElement("span");
      tick.className = "timeline-tick";
      tick.style.left = `${(timestamp - start) / (end - start) * 100}%`;
      tick.textContent = formatter.format(new Date(timestamp * 1000));
      axis.append(tick);
    }
    this._addNowMarker(axis, true);
    for (const row of rows) {
      const item = document.createElement("li");
      item.className = "program-row";
      const service = document.createElement("div");
      service.className = "program-service";
      const serviceName = document.createElement("strong");
      serviceName.textContent = row.service.name;
      const more = document.createElement("button");
      more.type = "button";
      more.className = "program-more";
      const missing = row.events ? this._scheduleWarnings(row.events, start, end) : [
        !row.current && `${this.card._t("programCurrent")}: ${this.card._t(row.current_status === "ambiguous" ? "programAmbiguous" : "programIncomplete")}`,
        !row.next && `${this.card._t("programNext")}: ${this.card._t(row.next_status === "ambiguous" ? "programAmbiguous" : "programIncomplete")}`,
      ].filter(Boolean);
      more.textContent = missing.length ? "⋯ !" : "⋯";
      const moreLabel = [this.card._t("programDetailsFor").replace("{service}", row.service.name), ...missing].join(" · ");
      more.setAttribute("aria-label", moreLabel);
      more.title = moreLabel;
      more.addEventListener("click", () => this.open(row, null, available, stale, more));
      service.append(serviceName, more);
      const content = document.createElement("div");
      content.className = "program-content";
      content.style.width = `${width}px`;
      const track = document.createElement("div");
      track.className = "program-track";
      this._addNowMarker(track, false);
      const observations = row.events
        ? row.events.map((event) => {
          const { status, next } = this._eventKind(row, event);
          return [event, status, next];
        })
        : [[row.current, row.current_status, false], [row.next, row.next_status, true]];
      for (const [event, status, next] of observations) {
        if (!event) continue;
        const interval = this.card._formatEventInterval(event.begin_timestamp, event.end_timestamp);
        const left = Math.max(start, event.begin_timestamp);
        const right = Math.min(end, event.end_timestamp);
        if (right <= left) continue;
        const bar = document.createElement("button");
        bar.type = "button";
        bar.className = `program-bar${next ? " next" : ""}`;
        bar.style.left = `${(left - start) / (end - start) * 100}%`;
        bar.style.width = `${(right - left) / (end - start) * 100}%`;
        const candidate = next && status === "candidate" ? this.card._t("programCandidate") : "";
        const indicator = document.createElement("span");
        indicator.className = "program-recording";
        indicator.setAttribute("aria-hidden", "true");
        bar.append(indicator);
        const recordingBar = {
          bar, indicator, event, service: row.service.name, status, next, interval, candidate,
          title: [event.title, interval, candidate].filter(Boolean).join(" · "),
        };
        this.recordingBars.push(recordingBar);
        this._updateRecordingBar(recordingBar);
        const title = document.createElement("strong");
        title.textContent = `${event.title}${candidate ? " ?" : ""}`;
        bar.append(title);
        if ((right - left) / (end - start) * width >= 200) {
          const time = document.createElement("span");
          time.className = "program-bar-time";
          time.textContent = `${formatter.format(new Date(event.begin_timestamp * 1000))} – ${formatter.format(new Date(event.end_timestamp * 1000))}`;
          bar.append(time);
        }
        bar.addEventListener("click", () => this.open(row, row.events ? event : next, available, stale, bar));
        track.append(bar);
      }
      content.append(track);
      item.append(service, content);
      list.append(item);
    }
    this.updateNow();
  }

  /** Refresh recording indicators without replacing the timeline or dialog. */
  updateRecordings() {
    for (const bar of this.recordingBars) this._updateRecordingBar(bar);
  }

  /** Keep the visual icon and accessible program label in sync. */
  _updateRecordingBar({ bar, indicator, event, service, status, next, interval, candidate, title }) {
    const now = Date.now() / 1000;
    const current = event.begin_timestamp <= now && now < event.end_timestamp;
    const recording = event.recording === true && current;
    const scheduled = event.scheduled_recording === true && event.begin_timestamp > now;
    const kind = this._eventLabel(event, status, next, now);
    const label = [service, kind, event.title, interval, candidate].filter(Boolean).join(" · ");
    bar.setAttribute("data-current", String(current));
    indicator.hidden = !recording && !scheduled;
    indicator.textContent = recording ? "● REC" : "◷ REC";
    indicator.setAttribute("data-scheduled", String(scheduled && !recording));
    const suffix = recording ? ` · ${this.card._t("programRecording")}`
      : scheduled ? ` · ${this.card._t("programRecordingScheduled")}` : "";
    bar.setAttribute("aria-label", label + suffix);
    bar.title = title + suffix;
  }

  _addNowMarker(parent, label) {
    const line = document.createElement("span");
    line.className = "timeline-now";
    line.setAttribute("aria-hidden", "true");
    parent.append(line);
    this.nowMarkers.push(line);
    if (label) {
      const text = document.createElement("span");
      text.className = "timeline-now-label";
      text.setAttribute("aria-hidden", "true");
      parent.append(text);
      this.nowLabel = text;
      this.nowMarkers.push(text);
    }
  }

  /** Move the current-time marker when Home Assistant updates the card. */
  updateNow() {
    if (!this.nowMarkers.length) return;
    const now = Date.now() / 1000;
    const visible = now >= this.start && now < this.end;
    for (const marker of this.nowMarkers) {
      marker.hidden = !visible;
      if (visible) marker.style.left = `${(now - this.start) / (this.end - this.start) * 100}%`;
    }
    if (visible) {
      this.nowLabel.textContent = `${this.card._t("programNow")} · ${this.card._dateFormatter("tick").format(new Date(now * 1000))}`;
    }
    this.updateRecordings();
  }

  /** Detect gaps and overlaps without asserting that receiver data is complete. */
  _scheduleWarnings(events, start, end) {
    let cursor = start;
    let incomplete = false;
    let ambiguous = false;
    for (const event of events) {
      const left = Math.max(start, event.begin_timestamp);
      const right = Math.min(end, event.end_timestamp);
      if (right <= left) continue;
      if (left > cursor) incomplete = true;
      if (left < cursor && cursor > start) ambiguous = true;
      cursor = Math.max(cursor, right);
    }
    if (cursor < end) incomplete = true;
    return [
      incomplete && this.card._t("programIncomplete"),
      ambiguous && this.card._t("programAmbiguous"),
    ].filter(Boolean);
  }

  /** Preserve current and next labels while marking further observations separately. */
  _eventKind(row, event) {
    const same = (other) => other && other.id === event.id && other.begin_timestamp === event.begin_timestamp;
    if (same(row.current)) return { next: false, status: row.current_status };
    if (same(row.next)) return { next: true, status: row.next_status };
    return { next: true, status: "observed" };
  }

  _eventLabel(event, status, next, now = Date.now() / 1000) {
    if (event && event.begin_timestamp <= now && now < event.end_timestamp) return this.card._t("programCurrent");
    return this.card._t(status === "observed" || !next ? "programObserved" : "programNext");
  }

  /** Open one event or all observations for a channel. */
  open(row, selected, available, stale, opener) {
    this.clearMovieLookups();
    const dialog = this.card._node("program-dialog");
    dialog.setAttribute("data-single", String(Boolean(selected) || selected === false));
    if (this.opener && this.opener !== opener) this.opener.setAttribute("data-selected", "false");
    this.opener = opener;
    opener.setAttribute("data-selected", "true");
    this.card._node("program-dialog-title").textContent = row.service.name;
    this.card._node("program-dialog-notice").textContent = "";
    const body = this.card._node("program-dialog-body");
    body.replaceChildren();
    if (row.events) {
      const events = selected ? [selected] : row.events;
      if (!selected) {
        for (const warning of this._scheduleWarnings(row.events, this.start, this.end)) {
          const notice = document.createElement("span");
          notice.className = "notice";
          notice.textContent = warning;
          body.append(notice);
        }
      }
      for (const event of events) {
        const { next, status } = this._eventKind(row, event);
        body.append(this._eventCard(event, status, next, available, stale, Boolean(selected), row.service.name));
      }
    } else {
      if (selected !== true) body.append(this._eventCard(row.current, row.current_status, false, available, stale, selected === false, row.service.name));
      if (selected !== false) body.append(this._eventCard(row.next, row.next_status, true, available, stale, selected === true, row.service.name));
    }
    if (!dialog.open) dialog.showModal();
  }

  /** Render a selected event or one event in a channel's overview. */
  _eventCard(event, status, next, available, stale, selected = false, service = "") {
    const card = document.createElement("article");
    card.className = "program-card";
    card.setAttribute("data-selected", String(selected));
    const kind = document.createElement("span");
    kind.className = "program-kind";
    kind.textContent = event ? this._eventLabel(event, status, next)
      : this.card._t(next ? "programNext" : "programCurrent");
    card.append(kind);
    if (!event) {
      const message = document.createElement("span");
      message.className = "notice";
      message.textContent = this.card._t(status === "ambiguous" ? "programAmbiguous" : "programIncomplete");
      card.append(message);
      return card;
    }
    const title = document.createElement("strong");
    title.textContent = event.title;
    const time = document.createElement("span");
    time.className = "program-time";
    time.textContent = selected
      ? this.card._formatProgramDetailInterval(event.begin_timestamp, event.end_timestamp)
      : this.card._formatEventInterval(event.begin_timestamp, event.end_timestamp);
    time.title = this.card._formatEventInterval(event.begin_timestamp, event.end_timestamp);
    card.append(title, time);
    if (next && status === "candidate") {
      const notice = document.createElement("span");
      notice.className = "program-candidate";
      notice.textContent = this.card._t("programCandidate");
      card.append(notice);
    }
    const description = [event.shortdesc, event.longdesc !== event.shortdesc ? event.longdesc : ""].filter(Boolean).join("\n\n");
    if (this.card._tmdbEnabled && event.title) {
      const info = this.card._movieInfo(event.title);
      this.movieLookups.push(info);
      if (selected) {
        card.append(info.createView(description));
        info.load();
      } else {
        if (description) card.append(this.card._description(description));
        const details = document.createElement("details");
        const summary = document.createElement("summary");
        summary.textContent = this.card._t("movieSection");
        details.append(summary, info.createView());
        details.addEventListener("toggle", () => { if (details.open) info.load(); else info.cancel(); });
        card.append(details);
      }
    } else if (description) card.append(this.card._description(description));
    if ((this.card._receiverControlAvailable || this.card._instantRecordAvailable) && !stale) {
      const controls = document.createElement("div");
      controls.className = "receiver-program-controls";
      const label = document.createElement("strong");
      label.textContent = this.card._t("receiverOnTv");
      const notice = document.createElement("p");
      notice.className = "notice";
      notice.setAttribute("role", "status");
      const now = Date.now() / 1000;
      const current = event.begin_timestamp <= now && now < event.end_timestamp;
      if (!current) notice.textContent = this.card._t("receiverOnlyCurrent");
      controls.append(label, notice);
      if (this.card._receiverControlAvailable) {
        const button = document.createElement("button");
        button.type = "button";
        button.textContent = this.card._t("receiverSwitch");
        button.disabled = !current;
        button.addEventListener("click", () => this.card._switchReceiverChannel(event, service, button, notice));
        controls.append(button);
      }
      if (this.card._instantRecordAvailable) {
        const button = document.createElement("button");
        button.type = "button";
        button.textContent = this.card._t("instantRecord");
        button.disabled = !current || event.recording === true;
        button.addEventListener("click", () => this.card._startInstantRecording(event, service, button, notice));
        controls.append(button);
      }
      card.append(controls);
    }
    card.append(this.card._timerControl(event, available, event.title, stale, service));
    return card;
  }
}
