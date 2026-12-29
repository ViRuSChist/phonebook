"use strict";
const $ = selector => document.querySelector(selector);
const reportHost = location.protocol + "//" + location.hostname + ":8001";
$("#reportDocs").href = reportHost + "/docs";
const paths = {
  book: "M5 3h14a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5z M3 8h4 M3 16h4 M11 15q2-4 6 0 M14 8a2 2 0 1 0 .01 0",
  people: "M3 20v-2a5 5 0 0 1 5-5h2a5 5 0 0 1 5 5v2 M9 3a4 4 0 1 0 .01 0 M16 4q6 3 0 6 M18 14q4 1 3 6",
  chart: "M3 3v18h18 M8 16v-5 M13 16V5 M18 16V9",
  plus: "M5 12h14 M12 5v14",
  close: "M6 6l12 12 M18 6L6 18",
  search: "M10 3a7 7 0 1 0 .01 0 M15 15l6 6",
  edit: "M4 16L17 3l4 4L8 20l-5 1z M14 6l4 4",
  trash: "M3 6h18 M9 6V3h6v3 M5 6l1 15h12l1-15 M10 10v7 M14 10v7"
};

function icon(key) {
  return '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="' +
    paths[key] + '"/></svg>';
}
document.querySelectorAll("[data-icon]").forEach(el => el.innerHTML = icon(el.dataset.icon));
const palette = [
  ["#168776", "#d9f4eb"],
  ["#5466c2", "#e9edff"],
  ["#b96725", "#ffeddc"],
  ["#9950a6", "#f6e5fc"],
  ["#337da6", "#e1f4ff"]
];
const colors = id => palette[(id - 1) % palette.length];
// Имена и примечания могут содержать символы HTML.
const escapeText = text => String(text).replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">",
  "&gt;");
const content = $("#content"),
  dialog = $("dialog"),
  form = $("form"),
  search = $("#search");
let groups = [],
  selected = null,
  version = 0;

async function request(url, method = "GET", data) {
  let response;
  try {
    response = await fetch(url, {
      method,
      headers: data ? {
        "Content-Type": "application/json"
      } : {},
      body: JSON.stringify(data),
      signal: AbortSignal.timeout(10000)
    });
  } catch {
    throw Error(url.startsWith(reportHost) ? "Сервис отчётов недоступен. Проверьте порт 8001." :
      "Нет связи со справочником. Проверьте подключение и повторите попытку.");
  }
  // После удаления сервер возвращает пустой ответ.
  if (response.status === 204) return;
  const result = await response.json();
  if (!response.ok) throw Error(result.detail || "Ошибка сервера");
  return result;
}

function navigation() {
  const group = groups.find(g => g.id === selected);
  $("h1").textContent = selected === "report" ? "Отчёт по группам" : group?.name || "Все контакты";
  $("#all small").textContent = groups.reduce((sum, g) => sum + g.total, 0);
  $("#all").classList.toggle("active", selected === null);
  $("#report").classList.toggle("active", selected === "report");
  $("#groups").replaceChildren();
  for (const g of groups) {
    const item = document.createElement("div");
    item.className = "group";
    item.innerHTML = `<button class="${selected===g.id ? 'active':''}"><span class="dot" style="--color:${colors(g.id)[0]}"></span>${escapeText(g.name)}<small>${g.total}</small></button>
      <button data-icon="edit" title="Изменить группу">${icon("edit")}</button>`;
    item.firstElementChild.onclick = () => select(g.id);
    item.lastElementChild.onclick = () => groupForm(g);
    $("#groups").append(item);
  }
}

function showContacts(items) {
  if (!items.length) {
    const filtered = search.value.trim();
    const title = filtered ? "Ничего не найдено" : "Здесь пока нет контактов";
    const hint = filtered ? "Проверьте имя или попробуйте ввести часть номера." :
      groups.length ? "Добавьте первый контакт в справочник." : "Сначала создайте группу для контактов.";
    content.innerHTML =
      `<div class="empty"><i>${icon(filtered?"search":"people")}</i><h3>${title}</h3>
      <p class="sub">${hint}</p><button class="active">${filtered?"Сбросить поиск":groups.length?"Добавить контакт":"Создать группу"}</button></div>`;
    $(".empty button").onclick = () => filtered ? select(selected) : $("#newContact").click();
    return;
  }
  content.innerHTML =
    '<div class="panel"><div class="row head"><span>Контакт</span><span>Телефон</span><span>Группа</span></div></div>';
  for (const c of items) {
    const group = groups.find(g => g.id === c.group_id);
    const [fg, bg] = colors(c.group_id);
    const initials = c.name.split(/\s+/).slice(0, 2).map(s => Array.from(s)[0]).join("").toUpperCase();
    const row = document.createElement("div");
    row.className = "row";
    row.innerHTML = `<div class="person"><span class="avatar" style="--fg:${fg};--bg:${bg}">${escapeText(initials)}</span>
      <div><strong>${escapeText(c.name)}</strong><div class="sub">${escapeText(c.email)}</div></div></div>
      <a href="tel:${c.phone}">${escapeText(c.phone)}</a>
      <span class="tag"><span class="dot" style="--color:${fg}"></span>${escapeText(group?.name || "—")}</span>
      <div class="actions"><button data-icon="edit" title="Изменить контакт">${icon("edit")}</button>
      <button data-icon="trash" title="Удалить контакт">${icon("trash")}</button></div>
      ${c.note ? '<p class="note sub">'+escapeText(c.note)+'</p>' : ""}`;
    row.querySelector("[data-icon=edit]").onclick = () => contactForm(c);
    row.querySelector("[data-icon=trash]").onclick = () => confirmRemoval("contacts", c);
    $(".panel").append(row);
  }
}

function showReport(items) {
  // Сумму получаем из отчёта, а не из отфильтрованного списка.
  const total = items.reduce((sum, g) => sum + g.count, 0);
  content.innerHTML =
    `<div class="stats">Всего контактов<strong>${total}</strong></div>
    <div class="panel">${items.map(g => `<div class="bar"><b>${g.count}</b>${escapeText(g.name)}
    <div class="track"><div style="--color:${colors(g.id)[0]};width:${100*g.count/(total||1)}%"></div></div></div>`).join("") || '<p class="bar">Групп пока нет</p>'}</div>`;
}

async function refresh() {
  // При быстром вводе ответ на предыдущий запрос может прийти позже нового.
  const current = ++version;
  $("#error").textContent = "";
  const reporting = selected === "report";
  $("#searchBox").hidden = reporting;
  $("#newContact").hidden = reporting;
  try {
    const updated = await request("/api/groups");
    if (version !== current) return;
    groups = updated;
    const group = groups.find(g => g.id === selected);
    if (!reporting && !group) selected = null;
    navigation();
    const params = new URLSearchParams({
      q: search.value
    });
    if (group) params.set("group_id", group.id);
    const rows = await request(reporting ? reportHost + "/api/reports/groups" : "/api/contacts?" +
      params);
    if (current === version) reporting ? showReport(rows) : showContacts(rows);
  } catch (error) {
    if (current !== version) return;
    $("#error").textContent = error.message;
    content.innerHTML = '<button class="active">Повторить</button>';
    $("#content button").onclick = refresh;
  }
}

function select(value) {
  selected = value;
  search.value = "";
  // Сразу убираем старый список на случай ошибки при загрузке нового.
  content.replaceChildren();
  navigation();
  refresh();
}

function openForm(title, html, action, removing = false) {
  $("h2").textContent = title;
  $("#fields").innerHTML = html;
  $("#warning").textContent = "";
  $("#remove")?.remove();
  $("#save").textContent = removing ? "Удалить" : "Сохранить";
  $("#save").classList.toggle("danger", removing);
  form.onsubmit = async event => {
    event.preventDefault();
    $("#save").disabled = true;
    try {
      await action(Object.fromEntries(new FormData(form)));
      dialog.close();
      await refresh();
    } catch (error) {
      $("#warning").textContent = error.message;
    } finally {
      $("#save").disabled = false;
    }
  };
  if (!dialog.open) dialog.showModal();
  form.querySelector("input")?.focus();
}

function confirmRemoval(entity, item) {
  const group = entity === "groups";
  openForm(group ? "Удалить группу?" : "Удалить контакт?",
    "Запись «" + escapeText(item.name) + "» будет удалена.", async () => {
      await request("/api/" + entity + "/" + item.id, "DELETE");
      if (group && selected === item.id) selected = null;
    }, true);
}

function groupForm(group) {
  openForm(group ? "Изменить группу" : "Новая группа",
    '<label>Название *<input name="name" maxlength="50" required></label>', data =>
    request(group ? "/api/groups/" + group.id : "/api/groups", group ? "PUT" : "POST", data));
  if (group) {
    form.elements.namedItem("name").value = group.name;
    $("dialog .actions").insertAdjacentHTML("afterbegin",
      '<button type="button" id="remove">Удалить</button>');
    $("#remove").onclick = () => confirmRemoval("groups", group);
  }
}

function contactForm(contact) {
  if (!groups.length) return groupForm();
  openForm(contact ? "Изменить контакт" : "Новый контакт", $("#contactFields").innerHTML, async data => {
    // Значение из select приходит строкой, API принимает целое число.
    data.group_id = Number(data.group_id);
    await request(contact ? "/api/contacts/" + contact.id : "/api/contacts", contact ? "PUT" :
      "POST", data);
    // После переноса из выбранной группы открываем группу назначения.
    if (selected !== null) selected = data.group_id;
    search.value = "";
  });
  for (const g of groups) $("select").add(new Option(g.name, g.id));
  if (selected) $("select").value = selected;
  if (contact)
    for (const el of form.elements)
      if (el.name) el.value = contact[el.name];
}

$("#all").onclick = () => select(null);
$("#report").onclick = () => select("report");
$("#newContact").onclick = () => contactForm();
$("#newGroup").onclick = () => groupForm();
document.querySelectorAll(".cancel").forEach(el => el.onclick = () => dialog.close());
search.oninput = refresh;
refresh();
