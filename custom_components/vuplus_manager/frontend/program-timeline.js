/** Render a bounded, horizontally scrollable TV program timeline. */
export class ProgramTimeline {
  /** Use the card's translations, event details and timer controls. */
  constructor(card) {
    this.card = card;
  }

  /** Render a shared time scale and one row per selected service. */
  render(rows, start, end, available, stale) {
    const axis = this.card._node("browse-axis");
    const list = this.card._node("browse-events");
    const width = Math.max(200, (end - start) / 3600 * 200);
    axis.replaceChildren();
    axis.style.width = `${width}px`;
    list.replaceChildren();
    const formatter = this.card._dateFormatter("tick");
    for (let timestamp = start; timestamp < end; timestamp += 7200) {
      const tick = document.createElement("span");
      tick.className = "timeline-tick";
      tick.style.left = `${(timestamp - start) / (end - start) * width}px`;
      tick.textContent = formatter.format(new Date(timestamp * 1000));
      axis.append(tick);
    }
    for (const row of rows) {
      const item = document.createElement("li");
      item.className = "program-row";
      const service = document.createElement("strong");
      service.className = "program-service";
      service.textContent = row.service.name;
      const content = document.createElement("div");
      content.className = "program-content";
      content.style.width = `${width}px`;
      const track = document.createElement("div");
      track.className = "program-track";
      track.setAttribute("aria-hidden", "true");
      for (const event of [row.current, row.next].filter(Boolean)) {
        const left = Math.max(start, event.begin_timestamp);
        const right = Math.min(end, event.end_timestamp);
        if (right <= left) continue;
        const bar = document.createElement("span");
        bar.className = "program-bar";
        const leftPx = (left - start) / (end - start) * width;
        bar.style.left = `${leftPx}px`;
        bar.style.width = `${Math.min(width - leftPx, Math.max(1, (right - left) / (end - start) * width))}px`;
        bar.textContent = event.title;
        bar.title = event.title;
        track.append(bar);
      }
      const cards = document.createElement("div");
      cards.className = "program-cards";
      cards.append(
        this._eventCard(row.current, row.current_status, false, available, stale),
        this._eventCard(row.next, row.next_status, true, available, stale),
      );
      content.append(track, cards);
      item.append(service, content);
      list.append(item);
    }
  }

  /** Keep program details and actions accessible even for very short time bars. */
  _eventCard(event, status, next, available, stale) {
    const card = document.createElement("article");
    card.className = "program-card";
    const kind = document.createElement("span");
    kind.className = "program-kind";
    kind.textContent = this.card._t(next ? "programNext" : "programCurrent");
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
    time.textContent = this.card._formatEventInterval(event.begin_timestamp, event.end_timestamp);
    card.append(title, time);
    if (next && status === "candidate") {
      const notice = document.createElement("span");
      notice.className = "program-candidate";
      notice.textContent = this.card._t("programCandidate");
      card.append(notice);
    }
    if (event.longdesc || event.shortdesc) {
      const details = this.card._itemDetails(card, "eventDetails");
      const description = document.createElement("p");
      description.textContent = [event.shortdesc, event.longdesc !== event.shortdesc ? event.longdesc : ""].filter(Boolean).join("\n\n");
      details.append(description);
    }
    card.append(this.card._timerControl(event, available, event.title, stale));
    return card;
  }
}
