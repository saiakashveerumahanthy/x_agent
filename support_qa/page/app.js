"use strict";
{
  const $ = (id) => document.getElementById(id);
  const LABELS = { delay_or_cancellation: "delay or cancellation", technical_fault: "technical fault", account_access: "account access",
    product_quality: "product quality", staff_service: "staff service" };
  const WORDS = ["", "Harmful", "Weak", "Acceptable", "Good", "Excellent"];
  const FILTERS = [["all", "All"], ["low", "Below 3"], ["check", "Needs a check"]];
  const state = { data: null, company: "", filter: "all", search: "", chosen: null, point: null,
    rating: null, saved: null, showAI: false, busy: false, skipped: new Set() };

  /** Build an element. Text is always added as text, never as HTML, because posts come from strangers. */
  function h(tag, props = {}, ...kids) {
    const node = document.createElement(tag);
    for (const [key, value] of Object.entries(props)) {
      if (value === null || value === undefined || value === false) continue;
      if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
      else if (key === "width") node.style.width = value;
      else node.setAttribute(key, value === true ? "" : value);
    }
    node.append(...kids.flat(Infinity).filter((kid) => kid !== null && kid !== undefined && kid !== false));
    return node;
  }
  const seen = (score) => Number(score.toFixed(1)); // colours and filters follow the number on screen
  const tone = (score) => (seen(score) < 3 ? "low" : seen(score) < 4 ? "mid" : "good");
  const label = (name) => LABELS[name] || name;
  const capital = (text) => text.charAt(0).toUpperCase() + text.slice(1);
  const plural = (count, word) => `${count} ${count === 1 ? word : word.endsWith("y") ? word.slice(0, -1) + "ies" : word + "s"}`;
  const say = (text) => { $("said").textContent = text; };
  const page = () => ((state.data?.demo ? ["people"] : ["people", "rate"]).includes(location.hash.slice(1)) ? location.hash.slice(1) : "replies");

  // A failed save stays on screen until a save works; reloading the data must not hide it.
  const problems = { load: "", save: "" };
  function problem(kind, text) {
    problems[kind] = text;
    $("notice").textContent = problems.save || problems.load;
    $("notice").hidden = !$("notice").textContent;
  }

  async function load() {
    const asked = state.company;
    try {
      const response = await fetch(`/api/data?company=${encodeURIComponent(asked)}`);
      if (!response.ok) throw new Error();
      const fresh = await response.json();
      if (asked !== state.company) return;
      const same = JSON.stringify(fresh) === JSON.stringify(state.data);
      state.data = fresh;
      problem("load", "");
      if (!same) draw();
    } catch { problem("load", state.data?.demo ? "The page lost its connection. It will try again by itself." : "The page lost its connection. Start it again with: python -m support_qa open"); }
  }

  async function send(path, body) {
    try {
      const response = await fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
      if (!response.ok) throw new Error();
      problem("save", "");
      return true;
    } catch { problem("save", "Your last change was NOT saved. Please try again."); return false; }
  }

  function chat(history) {
    const posts = [];
    for (const line of history.split("\n")) {
      const match = line.match(/^(Customer|Support): (.*)$/);
      if (match) posts.push([match[1], match[2]]);
      else if (posts.length) posts.at(-1)[1] += `\n${line}`;
    }
    return posts;
  }

  /** Show the reply with the AI's proof highlighted. */
  function withProof(text, quote) {
    if (!quote || !quote.trim()) return [text];
    const pattern = quote.trim().replace(/[.*+?^${}()|[\]\\]/g, "\\$&").replace(/\s+/g, "\\s+")
      .replace(/['’‘]/g, "['’‘]").replace(/["“”]/g, "[\"“”]");
    const found = new RegExp(pattern, "i").exec(text);
    if (!found) return [text];
    const end = found.index + found[0].length;
    return [text.slice(0, found.index), h("mark", {}, found[0]), text.slice(end)];
  }

  function conversation(reply, quote) {
    const earlier = chat(reply.history);
    const post = (who, content) => h("div", { class: who === "Support" ? "post ours" : "post" }, h("b", {}, who === "Support" ? reply.company : "Customer"), content);
    return h("div", { class: "chat now" },
      earlier.length ? h("details", { "data-keep": reply.id }, h("summary", {}, `Show ${plural(earlier.length, "earlier message")}`),
        h("div", { class: "chat" }, earlier.map(([who, text]) => post(who, text)))) : null,
      post("Customer", reply.customer_text), post("Support", withProof(reply.reply_text, quote)));
  }

  function dots(score) {
    return h("span", { class: `dots ${tone(score)}` }, [1, 2, 3, 4, 5].map((n) => h("i", { class: n <= score ? "on" : null, "aria-hidden": "true" })),
      h("span", {}, String(score)));
  }

  function finding(data) {
    const ranked = Object.entries(data.points).sort((a, b) => a[1] - b[1]);
    const { counts } = data;
    const left = counts.complaints - counts.scored;
    const waiting = [counts.unread ? `${plural(counts.unread, "reply")} still to read` : "", left ? `${plural(left, "complaint")} waiting for a score` : ""].filter(Boolean).join(", ");
    const title = !ranked.length ? "No checked scores yet"
      : ranked.at(-1)[1] - ranked[0][1] < 0.5 ? `Replies score ${data.average.toFixed(1)} out of 5, with no clear weak point`
        : `Replies are strongest on ${ranked.at(-1)[0]} and weakest on ${ranked[0][0]}`;
    return h("section", { class: "finding" }, h("div", { class: "inner" },
      h("div", {}, h("h1", {}, title),
        h("p", {}, data.average === null ? "" : `Average ${data.average.toFixed(1)} out of 5, from ${plural(counts.scored - counts.needs_check, "complaint reply")}. `, waiting ? `${capital(waiting)}.` : "")),
      h("ul", { class: "scale", "aria-label": "Average score for each point, out of 5" }, Object.entries(data.points).map(([name, score]) =>
        h("li", { class: name === ranked[0][0] ? "weakest" : null }, h("span", {}, capital(name)),
          h("span", { class: "track" }, h("i", { width: `${score * 20}%` })), h("b", {}, score.toFixed(1)))))));
  }

  function shown() {
    const words = state.search.trim().toLowerCase();
    return state.data.replies
      .filter((r) => (state.filter === "low" ? seen(r.overall) < 3 : state.filter === "check" ? r.needs_check : true))
      .filter((r) => !words || [r.company, r.agent, r.summary, r.customer_text, r.reply_text, label(r.category)].join(" ").toLowerCase().includes(words))
      .sort((a, b) => a.overall - b.overall);
  }

  function detail(reply) {
    const point = reply.points.find((p) => p.name === state.point) || [...reply.points].sort((a, b) => a.score - b.score).find((p) => p.quote) || reply.points[0];
    const copy = h("button", { id: "copy", onclick: async () => {
      try { await navigator.clipboard.writeText(reply.better_reply); copy.textContent = "Copied"; say("Copied"); }
      catch { copy.textContent = "Select the text to copy it"; }
    } }, "Copy this reply");
    return h("article", { class: "detail", id: "detail" },
      h("div", { class: "top" },
        h("div", {}, h("h2", {}, reply.summary),
          h("p", { class: "soft" }, [reply.company, reply.agent && `signed ${reply.agent}`, label(reply.category), `${reply.sentiment} customer`, `${reply.urgency} urgency`].filter(Boolean).join(" · "))),
        h("div", { class: `score ${tone(reply.overall)}` }, reply.overall.toFixed(1), h("small", {}, "out of 5"), reply.human_score ? h("small", {}, `You: ${reply.human_score}`) : null)),
      reply.needs_check ? h("div", { class: "warn" }, h("h3", {}, "Please check this score"),
        h("p", {}, `The AI could not prove it. It is left out of all averages. (${reply.problems})`),
        h("button", { id: "fair", onclick: async () => { if (await send("/api/checked", { id: reply.id })) { say("Saved"); await load(); } } }, "The score is fair, count it")) : null,
      conversation(reply, point.quote),
      h("div", {}, h("h3", {}, "Why it got this score"), h("p", { class: "soft" }, "Select a line to highlight its proof in the reply."),
        h("ul", { class: "points" }, reply.points.map((p) => h("li", {}, h("button", { id: `point-${p.name}`, "aria-pressed": String(p === point), onclick: () => { state.point = p.name; draw(); } },
          h("span", {}, capital(p.name)), dots(p.score), h("span", { class: "why" }, p.reason, p.quote.trim() ? "" : " (Nothing in the reply to highlight.)")))))),
      h("div", { class: "advice" },
        h("div", {}, h("h3", {}, "Feedback for the support person"), h("p", {}, reply.feedback)),
        h("div", {}, h("h3", {}, "A better reply"), h("p", {}, reply.better_reply), copy)));
  }

  function results() {
    const list = shown();
    const reply = list.find((r) => r.id === state.chosen) || list[0];
    const items = h("ul", { class: "list" }, list.map((r) => h("li", {}, h("button", { id: `reply-${r.id}`, "aria-current": r === reply ? "true" : null,
      onclick: () => { state.chosen = r.id; state.point = null; draw(); if (matchMedia("(max-width: 860px)").matches) $("detail").scrollIntoView(); } },
    h("span", { class: `score ${tone(r.overall)}` }, r.overall.toFixed(1)),
    h("span", {}, h("span", { class: "clip" }, r.customer_text), h("small", {}, `${r.company}${r.agent ? ` · ${r.agent}` : ""}`, r.needs_check ? h("span", { class: "flag" }, " · Needs a check") : null))))));
    return [items, reply ? detail(reply) : h("p", { class: "empty" }, "No replies match. Try another filter or search.")];
  }

  function replies(data) {
    if (!data.replies.length) {
      return [finding(data), h("div", { class: "empty" }, h("h2", {}, "No scored replies yet"), h("p", {}, "Run ", h("code", {}, "python -m support_qa review"), ". New scores appear here by themselves."))];
    }
    const [items, right] = results();
    return [finding(data), h("div", { class: "inner inbox" },
      h("section", { "aria-label": "Replies" }, h("div", { class: "tools" },
        h("label", { class: "hidden", for: "search" }, "Search"),
        h("input", { id: "search", type: "search", placeholder: "Search posts, people or topics", value: state.search, oninput: (e) => { state.search = e.target.value; draw(); } }),
        h("div", { class: "pick" }, FILTERS.map(([key, text]) => h("button", { id: `filter-${key}`, "aria-pressed": String(state.filter === key), onclick: () => { state.filter = key; draw(); } }, text)))),
      items, h("p", { style: "margin-top:1rem" }, h("a", { href: "/reviews.csv" }, "Download all reviews (CSV)"))), right)];
  }

  function people(data) {
    const advice = (p) => (!p.work_on ? "Not enough replies yet" : p.work_on === "none" ? "No clear weak point" : `Work on ${p.work_on}`);
    return h("div", { class: "inner sheet" }, h("h1", {}, "Who needs help with what"),
      h("p", { class: "soft" }, `Replies are grouped by the signature at the end of each post. Advice appears after ${data.min_replies} scored replies, because fewer say too little about a person.`),
      data.people.length ? h("ul", { class: "people" }, data.people.map((p) => h("li", { class: tone(p.average) },
        h("span", {}, h("b", {}, p.agent), h("span", { class: "soft" }, ` ${p.company}`)), h("span", { class: "soft" }, plural(p.replies, "reply")),
        h("span", { class: "track" }, h("i", { width: `${p.average * 20}%` })), h("span", { class: "score" }, p.average.toFixed(1)), h("span", {}, advice(p)))))
        : h("p", { class: "empty" }, "No scored replies with a signature yet."));
  }

  /** Shown after a rating is saved. Undo goes away once the AI's score is seen, so ratings stay independent. */
  function saved(reply, next) {
    return [h("h2", { class: "saved" }, `Saved: ${state.saved}, ${WORDS[state.saved].toLowerCase()}`),
      state.showAI ? [h("dl", { class: "compare" }, h("div", {}, h("dt", {}, "Your score"), h("dd", {}, String(state.saved))), h("div", { class: tone(reply.overall) }, h("dt", {}, "AI score"), h("dd", {}, reply.overall.toFixed(1)))),
        h("p", { style: "margin-top:1rem" }, reply.feedback)] : null,
      h("div", { class: "actions" }, h("button", { id: "next", class: "main", onclick: next }, "Next reply"),
        state.showAI ? null : [h("button", { id: "undo", disabled: state.busy, onclick: undo }, "Undo"),
          h("button", { id: "show-ai", onclick: () => { state.showAI = true; draw(); $("next").focus(); } }, "Show the AI's score")])];
  }

  function rate(data) {
    const waiting = data.replies.filter((r) => r.human_score === null);
    // Keep the same reply on screen while new scores arrive.
    let reply = data.replies.find((r) => r.id === state.rating);
    if (!reply || (reply.human_score !== null && state.saved === null)) {
      reply = waiting.find((r) => !state.skipped.has(r.id)) || waiting[0];
      state.rating = reply ? reply.id : null;
    }
    const { rated } = data.counts;
    const next = () => { state.rating = null; state.saved = null; state.showAI = false; draw(); scrollTo(0, 0); $("view").focus(); };
    const head = [h("h1", {}, "What would you score this reply?"),
      h("p", { class: "soft" }, "Pick a number and it is saved straight away. The AI's score stays hidden until you ask for it."),
      h("p", { style: "margin:0" }, `${rated} rated, ${waiting.length ? `${waiting.length} still waiting for you` : "none waiting"}.${rated < data.rating_goal ? ` Rate ${data.rating_goal} to see how well the AI agrees with you.` : ""}`),
      h("div", { class: "progress" }, h("i", { width: `${rated / Math.max(1, rated + waiting.length) * 100}%` }))];
    const body = !reply ? h("p", { class: "empty" }, "Nothing is waiting for your rating.") : [conversation(reply),
      state.saved !== null ? saved(reply, next)
        : [h("fieldset", {}, h("legend", {}, `Think about: ${Object.entries(data.weights).map(([n, w]) => `${n} ${Math.round(w * 100)}%`).join(", ")}`),
          h("div", { class: "choices" }, [1, 2, 3, 4, 5].map((n) => h("button", { id: `score-${n}`, disabled: state.busy, onclick: () => save(n) }, h("b", {}, String(n)), h("small", {}, WORDS[n]))))),
        h("div", { class: "actions" },
          waiting.length > 1 ? h("button", { id: "skip", onclick: () => { state.skipped.add(reply.id); if (waiting.every((r) => state.skipped.has(r.id))) state.skipped = new Set([reply.id]); next(); } }, "Skip for now") : null,
          h("span", { class: "soft" }, "You can also press 1 to 5."))]];
    // Earlier, these numbers would give away the AI's score for the reply just rated.
    const match = rated >= data.rating_goal ? data.agreement : null;
    return h("div", { class: "inner sheet rate" }, head, body, match ? h("section", { class: "match" }, h("h2", {}, "How well the AI agrees with you"),
      h("dl", { class: "compare", style: "margin-top:1rem" }, h("div", {}, h("dt", {}, "Within 1 point of you (goal 80%)"), h("dd", {}, `${Math.round(match.within_one * 100)}%`)),
        h("div", {}, h("dt", {}, "Average gap"), h("dd", {}, match.average_gap.toFixed(1))), h("div", {}, h("dt", {}, "AI compared with you"), h("dd", {}, Math.abs(match.ai_minus_you) < 0.05 ? "Even" : `${Math.abs(match.ai_minus_you).toFixed(1)} ${match.ai_minus_you > 0 ? "higher" : "lower"}`)))) : null);
  }

  async function change(score) {
    if (state.busy) return;
    const id = state.rating;
    state.busy = true;
    const ok = await send("/api/rate", { id, score });
    state.busy = false;
    if (ok && state.rating === id) state.saved = score;
    await load();
    draw();
    if (ok) say(score === null ? "Rating removed" : `Saved ${score}`);
    if (page() === "rate") $(state.saved === null ? "score-1" : "next")?.focus();
  }
  const save = (score) => change(score);
  const undo = () => change(null);

  function draw() {
    const { data } = state;
    if (!data) return;
    const focus = document.activeElement?.id;
    const caret = focus === "search" ? $("search").selectionStart : null;
    const scroll = document.querySelector(".list")?.scrollTop || 0;
    const open = new Set([...document.querySelectorAll("details[open]")].map((d) => d.dataset.keep));
    const name = page();
    document.querySelectorAll("nav a").forEach((a) => (a.hash === `#${name}` ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current")));
    const unrated = data.counts.scored - data.counts.rated;
    $("rated").textContent = unrated ? `${unrated} waiting` : "";
    $("demo").hidden = !data.demo;
    $("rate-link").hidden = data.demo;
    if ($("company").options.length !== data.companies.length + 1) {
      $("company").replaceChildren(new Option("All companies", ""), ...data.companies.map((c) => new Option(c, c)));
      $("company").value = state.company;
    }
    const empty = !data.counts.collected && h("div", { class: "empty" }, h("h2", {}, "No replies yet"), h("p", {}, "Run ", h("code", {}, "python -m support_qa fetch"), " to download some."));
    $("view").replaceChildren(...[empty || { replies, people, rate }[name](data)].flat());
    document.querySelectorAll("details").forEach((d) => { d.open = open.has(d.dataset.keep); });
    const list = document.querySelector(".list");
    if (list) list.scrollTop = scroll;
    if (focus && $(focus)) { $(focus).focus({ preventScroll: true }); if (caret !== null) $("search").setSelectionRange(caret, caret); }
  }

  $("company").addEventListener("change", (e) => { state.company = e.target.value; state.rating = null; state.saved = null; state.showAI = false; load(); });
  addEventListener("hashchange", () => { state.saved = null; state.showAI = false; draw(); scrollTo(0, 0); });
  addEventListener("keydown", (e) => {
    if (page() === "rate" && state.rating && state.saved === null && /^[1-5]$/.test(e.key) && !e.repeat && !e.ctrlKey && !e.altKey && !e.metaKey && e.target.tagName !== "SELECT") {
      save(Number(e.key));
    }
  });
  load();
  setInterval(() => { if (!document.hidden) load(); }, 10000);
}
