// Page de Kai (ADR 0025). RÈGLE : tout texte venu de Kai ou d'une vue est affiché par
// textContent, JAMAIS par innerHTML : un corps de mail est du texte, pas du code.
"use strict";

const $ = (id) => document.getElementById(id);

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function addMessage(kind, text, who) {
  const msg = el("div", "msg " + kind);
  if (who) msg.appendChild(el("span", "who", who));
  msg.appendChild(document.createTextNode(text));
  $("messages").appendChild(msg);
  msg.scrollIntoView({ block: "end" });
}

function listening(mode) {
  return mode ? "● l'agent " + mode + " t'écoute" : "● prêt";
}

// Étape 2 : chaque vue en carte générique (ses champs en texte). Les cartes propres à chaque
// type (mails, brouillon, agenda…) viennent à l'étape 3.
function flatten(value, indent) {
  if (value === null || value === undefined) return "—";
  if (Array.isArray(value)) {
    return value.map((item) => "\n" + indent + "• " + flatten(item, indent + "  ")).join("");
  }
  if (typeof value === "object") {
    return Object.entries(value)
      .map(([key, item]) => "\n" + indent + key + " : " + flatten(item, indent + "  "))
      .join("");
  }
  return String(value);
}

function addView(view) {
  const card = el("article", "card");
  const close = el("span", "close", "✕");
  close.addEventListener("click", () => card.remove());
  const { type, title, ...fields } = view;
  card.append(close, el("h2", null, title || type), el("pre", null, flatten(fields, "").trim()));
  $("views").prepend(card);
}

function setBusy(busy, status) {
  $("input").disabled = busy;
  $("send").disabled = busy;
  $("status").textContent = status;
  if (!busy) $("input").focus();
}

async function send(event) {
  event.preventDefault();
  const message = $("input").value.trim();
  if (!message) return;
  $("input").value = "";
  addMessage("me", message);
  setBusy(true, "● Kai réfléchit…");
  try {
    const reply = await pywebview.api.send(message);
    if (reply.error) {
      addMessage("kai error", reply.error, "Kai");
    } else {
      addMessage("kai", reply.text, reply.agent ? "Kai·" + reply.agent : "Kai");
      reply.views.forEach(addView);
    }
    setBusy(false, listening(reply.mode));
  } catch (err) {
    addMessage("kai error", "La fenêtre n'a pas pu joindre Kai.", "Kai");
    setBusy(false, "● prêt");
  }
}

window.addEventListener("pywebviewready", async () => {
  const hello = await pywebview.api.hello();
  $("source").textContent = "Données de TEST (source : " + hello.source + ")";
  if (hello.warning) addMessage("kai error", hello.warning, "Kai");
  $("composer").addEventListener("submit", send);
  setBusy(false, listening(hello.mode));
});
