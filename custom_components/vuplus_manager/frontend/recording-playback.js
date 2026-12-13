/** Render and control a selected recording on the receiver's native player. */
export class RecordingPlayback {
  /** Keep duplicate responsive detail views synchronized. */
  constructor(card) {
    this.card = card;
    this.views = [];
    this.busy = false;
  }

  /** Forget controls belonging to a replaced recording list or selection. */
  reset() {
    this.views = [];
  }

  /** Create one playback panel without exposing receiver paths. */
  render(recording, folderId) {
    const panel = document.createElement("section");
    panel.className = "recording-playback";
    const title = document.createElement("strong");
    title.textContent = this.card._t("playbackTitle");
    const hint = document.createElement("p");
    hint.className = "notice";
    hint.textContent = this.card._t("playbackHint");
    const notice = document.createElement("p");
    notice.className = "notice";
    notice.setAttribute("role", "status");
    const buttons = {};
    for (const [action, label] of [
      ["start", "playbackStart"], ["pause", "playbackPause"],
      ["resume", "playbackResume"], ["stop", "playbackStop"],
    ]) {
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = this.card._t(label);
      button.addEventListener("click", () => this.send(recording, folderId, action));
      buttons[action] = button;
      this.card._recordingActionButtons.push(button);
    }
    const actions = document.createElement("div");
    actions.className = "recording-playback-actions";
    actions.append(buttons.start, buttons.pause, buttons.resume, buttons.stop);
    panel.append(title, hint, notice, actions);
    const view = { recording, notice, buttons };
    this.views.push(view);
    this.update(view, recording.playback_active === true, "", false);
    return panel;
  }

  /** Show the selected-file status without inferring whether it is paused. */
  update(view, active, message, blocked) {
    view.notice.textContent = message || this.card._t(active ? "playbackSelected" : "playbackReady");
    for (const [action, button] of Object.entries(view.buttons)) {
      button.hidden = action === "start" ? active : !active;
      button.disabled = blocked || this.busy || Boolean(this.card._recordingActionBusy);
    }
  }

  /** Send one confirmed start or explicit remote command to the selected file. */
  async send(recording, folderId, action) {
    if (this.busy || this.card._recordingActionBusy) return;
    if (action === "start" && !window.confirm(
      this.card._t("playbackConfirm").replace("{title}", recording.title || this.card._t("noTitle")),
    )) return;
    const requestId = this.card._requestId;
    this.busy = true;
    this.card._recordingActionBusy = true;
    for (const button of this.card._recordingActionButtons) button.disabled = true;
    for (const view of this.views) {
      if (view.recording === recording) this.update(view, recording.playback_active === true, this.card._t("playbackChecking"), false);
    }
    let message;
    let blocked = false;
    try {
      const result = await this.card._hass.callWS({
        type: "vuplus_manager/recordings/playback", entry_id: this.card._config.entry_id,
        action, token: recording.playback_token, confirm: true,
        ...(folderId ? { folder_id: folderId } : {}),
      });
      if (typeof result.same_recording !== "boolean"
          || result.outcome !== (action === "start" ? "selected" : "command_sent")
          || (action === "start" && !result.same_recording)) {
        throw new Error("Invalid playback response");
      }
      recording.playback_active = result.same_recording;
      message = this.card._t(action === "start" ? "playbackOpened" : "playbackCommandSent");
    } catch (error) {
      blocked = true;
      message = this.card._t({
        playback_standby: "playbackStandby",
        playback_in_use: "playbackInUse",
        playback_changed: "playbackChanged",
      }[error?.code] || "playbackError");
      console.error("Could not verify receiver playback operation", error);
    } finally {
      this.busy = false;
      this.card._recordingActionBusy = false;
    }
    if (requestId !== this.card._requestId) return;
    for (const button of this.card._recordingActionButtons) button.disabled = false;
    for (const view of this.views) {
      if (view.recording === recording) this.update(view, recording.playback_active === true, message, blocked);
    }
    this.card._setActionNotice(message);
  }
}
