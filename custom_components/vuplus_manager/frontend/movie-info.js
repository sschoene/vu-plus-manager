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
  createView() {
    const root = document.createElement("section");
    root.className = "movie-info";
    root.style.margin = "12px 0";
    root.style.overflowWrap = "anywhere";
    this.views.push(root);
    this.renderView(root);
    return root;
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
    const privacy = node("small", this.t("moviePrivacy"));
    privacy.style.display = "block";
    if (this.state === "loading") output.append(node("p", this.t("movieLoading")));
    if (this.state === "error") {
      output.append(node("p", this.t("movieError")));
      const retry = node("button", this.t("movieRetry"));
      retry.type = "button";
      retry.addEventListener("click", () => this.load(true));
      output.append(retry);
    }
    if (this.state === "choices") {
      output.append(node("p", this.t(this.matches.length ? "movieChoose" : "movieNone")));
      if (!this.complete) output.append(node("p", this.t("movieIncomplete")));
      for (const match of this.matches) {
        const choice = node("button", `${match.title}${match.year ? ` (${match.year})` : ""}`);
        choice.type = "button";
        choice.style.display = "block";
        choice.style.margin = "4px 0";
        choice.addEventListener("click", () => this.select(match.id));
        output.append(choice);
      }
    }
    if (this.state === "movie") {
      const movie = this.movie;
      output.append(node("strong", `${movie.title}${movie.year ? ` (${movie.year})` : ""}`));
      output.append(node("p", movie.votes > 0
        ? `${this.t("movieRating")}: ${movie.rating}/10 (${movie.votes})` : this.t("movieNoRating")));
      if (movie.overview) output.append(node("p", movie.overview));
      output.append(link(`https://www.themoviedb.org/movie/${movie.id}`, this.t("movieOnTmdb")));
      if (typeof movie.imdb_id === "string" && /^tt[0-9]{7,10}$/.test(movie.imdb_id)) {
        output.append(node("span", " · "), link(`https://www.imdb.com/title/${movie.imdb_id}/`, this.t("movieOnImdb")));
      }
      const change = node("button", this.t("movieChange"));
      change.type = "button";
      change.style.display = "block";
      change.addEventListener("click", () => { this.state = "choices"; this.render(); });
      output.append(change);
    }
    if (this.state === "choices" || this.state === "movie") {
      const footer = node("div");
      footer.style.display = "flex";
      footer.style.flexDirection = "column";
      footer.style.alignItems = "flex-start";
      footer.style.gap = "4px";
      footer.style.marginTop = "12px";
      const logo = node("img");
      logo.src = "/vuplus_manager/tmdb-logo.svg";
      logo.alt = "TMDB";
      logo.width = 90;
      footer.append(logo, node("small", "This product uses the TMDB API but is not endorsed or certified by TMDB."));
      output.append(footer);
    }
    root.replaceChildren(privacy, output);
  }
}
