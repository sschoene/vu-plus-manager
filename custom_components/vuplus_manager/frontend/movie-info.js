import { buttonIconStyles } from "./card-layout.js";

/** Manage an on-demand TMDB lookup shared by one or more detail views. */
export class MovieInfo {
  constructor(hass, entryId, title, t) {
    this.hass = hass;
    this.entryId = entryId;
    this.title = title;
    this.t = t;
    this.language = hass.language?.toLowerCase().startsWith("de") ? "de" : "en";
    this.views = [];
    this.state = "idle";
    this.matches = [];
    this.complete = false;
    this.sequence = 0;
  }
  /** Create a view whose state follows the shared lookup. */
  createView(description = "") {
    const root = document.createElement("section");
    root.className = "movie-info";
    root.descriptionText = description;
    this.views.push(root);
    this.renderView(root);
    return root;
  }

  /** Create the shared, always-visible TMDB attribution for a card footer. */
  static credit(t) {
    const footer = document.createElement("footer");
    footer.className = "tmdb-credit";
    footer.setAttribute("aria-label", t("movieCredits"));
    const style = document.createElement("style");
    style.textContent = `.tmdb-credit { display: flex; flex-direction: column; align-items: flex-start; gap: 5px; margin-top: 20px; padding-top: 14px; border-top: 1px solid var(--divider-color, #ddd); color: var(--secondary-text-color, #666); font-size: .75rem; line-height: 1.45; }
      .tmdb-credit-heading { color: var(--primary-text-color, #212121); font-weight: 600; }
      .tmdb-credit img { width: 90px; height: auto; }`;
    const heading = document.createElement("span");
    heading.className = "tmdb-credit-heading";
    heading.textContent = t("movieCredits");
    const logo = document.createElement("img");
    logo.src = "/vuplus_manager/tmdb-logo.svg";
    logo.alt = "TMDB";
    logo.width = 90;
    const notice = document.createElement("span");
    notice.textContent = "This product uses the TMDB API but is not endorsed or certified by TMDB.";
    footer.append(style, heading, logo, notice);
    return footer;
  }

  /** Show a compact description while retaining the complete receiver text. */
  static description(text, t) {
    const section = document.createElement("section");
    section.className = "detail-description";
    const heading = document.createElement("strong");
    heading.textContent = t("senderDescription");
    const paragraph = document.createElement("p");
    paragraph.textContent = text;
    section.append(heading, paragraph);
    if (text.length > 180) {
      paragraph.setAttribute("data-collapsed", "true");
      const toggle = document.createElement("button");
      toggle.type = "button";
      toggle.className = "detail-description-toggle";
      toggle.setAttribute("data-icon", "expand");
      toggle.textContent = t("searchCardShowMore");
      toggle.setAttribute("aria-expanded", "false");
      toggle.addEventListener("click", () => {
        const expanded = toggle.getAttribute("aria-expanded") !== "true";
        toggle.setAttribute("aria-expanded", String(expanded));
        paragraph.setAttribute("data-collapsed", String(!expanded));
        toggle.textContent = t(expanded ? "searchCardShowLess" : "searchCardShowMore");
        toggle.setAttribute("data-icon", expanded ? "collapse" : "expand");
      });
      section.append(toggle);
    }
    return section;
  }

  /** Search once when the user opens a particular item's details. */
  async load(retry = false) {
    if (this.state !== "idle" && !retry) return;
    const sequence = ++this.sequence;
    this.state = "loading";
    this.render();
    try {
      const { matches, complete } = await this.hass.callWS({
        type: "vuplus_manager/tmdb/search", entry_id: this.entryId, title: this.title, language: this.language,
      });
      if (sequence !== this.sequence) return;
      if (!Array.isArray(matches) || typeof complete !== "boolean" || matches.some((match) =>
        !match || !Number.isSafeInteger(match.id) || match.id <= 0 || typeof match.title !== "string")) {
        throw new Error("Invalid TMDB search response");
      }
      this.matches = matches;
      this.complete = complete;
      const normalize = (value) => value.trim().normalize("NFC").toLowerCase();
      const exact = matches.filter((match) => normalize(match.title) === normalize(this.title));
      if (complete && exact.length === 1) {
        await this.select(exact[0].id);
      } else {
        this.state = "choices";
        this.render();
      }
    } catch (error) {
      if (sequence !== this.sequence) return;
      this.state = "error";
      this.render();
      console.error("Could not search TMDB", error);
    }
  }

  /** Ignore an unfinished lookup when its detail view is closed. */
  cancel() {
    if (this.state !== "loading") return;
    this.sequence += 1;
    this.state = "idle";
    this.render();
  }

  /** Load the automatically matched or explicitly selected movie. */
  async select(id) {
    const sequence = ++this.sequence;
    this.state = "loading";
    this.render();
    try {
      const { movie } = await this.hass.callWS({
        type: "vuplus_manager/tmdb/details", entry_id: this.entryId, movie_id: id, language: this.language,
      });
      if (sequence !== this.sequence) return;
      if (!movie || movie.id !== id || typeof movie.title !== "string") {
        throw new Error("Invalid TMDB details response");
      }
      this.movie = movie;
      this.state = "movie";
      this.render();
    } catch (error) {
      if (sequence !== this.sequence) return;
      this.state = "error";
      this.render();
      console.error("Could not load TMDB movie details", error);
    }
  }

  /** Render the current lookup state into each responsive view. */
  render() {
    for (const root of this.views) this.renderView(root);
  }

  /** Render text and only fixed-origin, validated links. */
  renderView(root) {
    const node = (tag, text) => {
      const element = document.createElement(tag);
      if (text !== undefined) element.textContent = text;
      return element;
    };
    const link = (url, label) => {
      const anchor = node("a", label);
      anchor.href = url;
      anchor.target = "_blank";
      anchor.rel = "noopener noreferrer";
      return anchor;
    };
    const output = node("div");
    output.setAttribute("aria-live", "polite");
    const style = node("style", `
      ${buttonIconStyles()}
      .movie-info { display: block; width: 100%; min-width: 0; margin: 14px 0; overflow-wrap: anywhere; }
      .movie-card { display: flex; align-items: flex-start; gap: 16px; padding: 16px; border: 1px solid var(--divider-color, #ddd); border-radius: 12px; background: var(--secondary-background-color, #f3f5f7); }
      .movie-poster { flex: 0 0 94px; width: 94px; }
      .movie-poster img { display: block; width: 100%; height: auto; border-radius: 6px; }
      .movie-poster small { display: block; color: var(--secondary-text-color, #666); }
      .movie-content { min-width: 0; }
      .movie-label { display: block; margin-bottom: 8px; color: var(--secondary-text-color, #666); font-size: .72rem; font-weight: 600; text-transform: uppercase; letter-spacing: .04em; }
      .movie-title { display: block; font-size: .94rem; line-height: 1.3; }
      .movie-rating { margin: 10px 0 2px !important; font-size: 1.15rem; font-weight: 700; }
      .movie-star { color: #d39b27; }
      .movie-votes { color: var(--secondary-text-color, #666); font-size: .8rem; }
      .movie-links { display: flex; flex-wrap: wrap; gap: 12px; margin-top: 12px; font-size: .81rem; }
      .movie-links a, .movie-info button.movie-change { color: var(--primary-color, #03a9f4); }
      .movie-info button.movie-change { display: block; min-height: 36px; border: 0; padding: 4px 0; background: transparent; text-align: left; font-size: .75rem; }
      .movie-info details { margin-top: 12px; border-block: 1px solid var(--divider-color, #ddd); }
      .movie-info summary { cursor: pointer; padding: 12px 0; }
      .movie-info details p { white-space: pre-wrap; }
      .movie-privacy { display: block; margin-top: 10px; color: var(--secondary-text-color, #666); font-size: .69rem; line-height: 1.45; }
      .detail-description { margin-top: 18px; }
      .detail-description p { margin: 8px 0; white-space: pre-wrap; font-size: .875rem; line-height: 1.6; }
      .detail-description p[data-collapsed="true"] { display: -webkit-box; -webkit-line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden; }
      .detail-description button.detail-description-toggle { display: inline-block; min-height: 36px; border: 0; padding: 4px 0; background: transparent; color: var(--primary-color, #03a9f4); }
      @media (max-width: 600px) { .movie-poster { flex-basis: 76px; width: 76px; } .movie-card { padding: 12px; gap: 12px; } }
    `);
    if (this.state === "loading") output.append(node("p", this.t("movieLoading")));
    if (this.state === "error") {
      output.append(node("p", this.t("movieError")));
      const retry = node("button", this.t("movieRetry"));
      retry.type = "button";
      retry.setAttribute("data-icon", "refresh");
      retry.addEventListener("click", () => this.load(true));
      output.append(retry);
    }
    if (this.state === "choices") {
      output.append(node("p", this.t(this.matches.length ? "movieChoose" : "movieNone")));
      if (!this.complete) output.append(node("p", this.t("movieIncomplete")));
      for (const match of this.matches) {
        const choice = node("button", `${match.title}${match.year ? ` (${match.year})` : ""}`);
        choice.type = "button";
        choice.setAttribute("data-icon", "search");
        choice.style.display = "block";
        choice.style.margin = "4px 0";
        choice.addEventListener("click", () => this.select(match.id));
        output.append(choice);
      }
    }
    if (this.state === "movie") {
      const movie = this.movie;
      const card = node("div");
      card.className = "movie-card";
      if (typeof movie.poster_path === "string" && /^\/[A-Za-z0-9_-]{1,128}\.(?:jpg|jpeg|png|webp)$/.test(movie.poster_path)) {
        const poster = node("div");
        poster.className = "movie-poster";
        const image = node("img");
        image.src = `https://image.tmdb.org/t/p/w185${movie.poster_path}`;
        image.alt = this.t("moviePoster").replace("{title}", movie.title);
        image.loading = "lazy";
        image.referrerPolicy = "no-referrer";
        image.addEventListener("error", () => {
          image.hidden = true;
          poster.append(node("small", this.t("moviePosterError")));
        });
        poster.append(image);
        card.append(poster);
      }
      const content = node("div");
      content.className = "movie-content";
      const label = node("span", this.t("movieSection"));
      label.className = "movie-label";
      const title = node("strong", `${movie.title}${movie.year ? ` (${movie.year})` : ""}`);
      title.className = "movie-title";
      content.append(label, title);
      if (movie.votes > 0) {
        const rating = node("p");
        rating.className = "movie-rating";
        const star = node("span", "★ ");
        star.className = "movie-star";
        star.setAttribute("aria-hidden", "true");
        const score = `${new Intl.NumberFormat(this.language, { maximumFractionDigits: 1 }).format(movie.rating)} / 10`;
        rating.setAttribute("aria-label", `${this.t("movieRating")}: ${score}`);
        rating.append(star, node("span", score));
        const votes = node("div", `TMDB · ${this.t("movieVotes").replace("{count}", new Intl.NumberFormat(this.language).format(movie.votes))}`);
        votes.className = "movie-votes";
        content.append(rating, votes);
      } else content.append(node("p", this.t("movieNoRating")));
      const links = node("div");
      links.className = "movie-links";
      links.append(link(`https://www.themoviedb.org/movie/${movie.id}`, this.t("movieOnTmdb")));
      if (typeof movie.imdb_id === "string" && /^tt[0-9]{7,10}$/.test(movie.imdb_id)) {
        links.append(link(`https://www.imdb.com/title/${movie.imdb_id}/`, this.t("movieOnImdb")));
      }
      const change = node("button", this.t("movieChange"));
      change.type = "button";
      change.setAttribute("data-icon", "edit");
      change.className = "movie-change";
      change.addEventListener("click", () => { this.state = "choices"; this.render(); });
      content.append(links, change);
      card.append(content);
      output.append(card);
      if (root.descriptionText) output.append(MovieInfo.description(root.descriptionText, this.t));
      if (movie.overview) {
        const details = node("details");
        details.append(node("summary", this.t("movieMore")), node("p", movie.overview));
        output.append(details);
      }
    }
    if (this.state !== "movie" && root.descriptionText) {
      output.append(MovieInfo.description(root.descriptionText, this.t));
    }
    const privacy = node("small", this.t("moviePrivacy"));
    privacy.className = "movie-privacy";
    root.replaceChildren(style, output, privacy);
  }
}
