// @ts-check
'use strict';
// Vue integree « Forge » (LT01-04) : rendu du questionnaire, apercu du plan et diagnostics. Aucun acces reseau :
// chaque requete est un message vers l'extension (passerelle). Textes inseres par textContent uniquement.
(function () {
  // @ts-ignore fourni par VS Code dans la vue integree
  const host = acquireVsCodeApi();
  // @ts-ignore charge par model.js
  const Model = window.ForgeModel;
  const DEBOUNCE_MS = 400;
  const SEVERITY = {error: 'erreur', warning: 'avertissement', info: 'info'};
  const pending = new Map();
  let sequence = 0;
  let catalog = null;
  let answers = null;
  let profiles = {};
  let planSeq = 0;
  let timer = null;
  const root = document.getElementById('forge');

  function el(tag, attributes = {}, ...children) {
    const node = document.createElement(tag);
    for (const [key, value] of Object.entries(attributes)) {
      if (value === false || value === null || value === undefined) continue;
      if (key === 'class') node.className = value;
      else if (key === 'text') node.textContent = value;
      else node.setAttribute(key, value === true ? '' : String(value));
    }
    for (const child of children) node.append(child);
    return node;
  }

  function call(route, body) {
    const id = ++sequence;
    host.postMessage({type: 'request', id, route, body});
    return new Promise(resolve => pending.set(id, resolve));
  }

  window.addEventListener('message', event => {
    const message = event.data;
    if (!message || message.type !== 'reply' || !pending.has(message.id)) return;
    pending.get(message.id)(message);
    pending.delete(message.id);
  });

  const save = () => host.setState({answers});
  const field = (label, control, hint) => el('div', {class: 'field'}, el('label', {for: control.id, text: label}), control,
    hint ? el('p', {class: 'hint', text: hint}) : '');

  // --- Questionnaire -----------------------------------------------------------------
  function changed(rerender = true) {
    const removed = Model.prune(catalog, answers);
    save();
    if (rerender) render();
    if (removed.length) setNotice(`Retiré car la condition n'est plus remplie : ${removed.join(', ')}.`);
    schedulePlan();
  }

  function setNotice(text) {
    const notice = document.getElementById('notice');
    if (notice) notice.textContent = text;
  }

  function choices(legend, name, type, options, isChecked, onChange) {
    const set = el('fieldset', {}, el('legend', {text: legend}));
    for (const option of options) {
      const input = el('input', {type, name, value: option.id, id: `${name}-${option.id}`, checked: isChecked(option.id)});
      input.addEventListener('change', () => onChange(option.id, input.checked));
      set.append(el('label', {class: 'choice', for: input.id}, input, ` ${option.label}`));
    }
    return set;
  }

  function technologies() {
    const box = el('div', {});
    for (const category of catalog.categories) {
      const items = catalog.technologies.filter(item => item.category === category.id
        && (Model.available(catalog, answers, item) || answers.technologies.includes(item.id)));
      if (!items.length) continue;
      const set = el('fieldset', {}, el('legend', {text: category.label || category.id}));
      for (const item of items) {
        const conflict = Model.conflictWith(catalog, answers, item);
        const input = el('input', {type: 'checkbox', name: 'tech', value: item.id, id: `tech-${item.id}`,
                                   checked: answers.technologies.includes(item.id), disabled: Boolean(conflict) && !answers.technologies.includes(item.id)});
        input.addEventListener('change', () => {
          answers.technologies = input.checked ? [...answers.technologies, item.id] : answers.technologies.filter(id => id !== item.id);
          changed();
        });
        const label = el('label', {class: 'choice', for: input.id, title: item.description}, input, ` ${item.name}`);
        if (conflict) label.append(el('span', {class: 'hint', text: ` (incompatible avec ${conflict})`}));
        set.append(label);
        if (answers.technologies.includes(item.id) && item.versions.length > 1) {
          const version = el('select', {id: `version-${item.id}`, 'aria-label': `Version de ${item.name}`});
          for (const value of item.versions) version.append(el('option', {value, text: value, selected: answers.versions[item.id] === value}));
          version.addEventListener('change', () => { answers.versions[item.id] = version.value; changed(false); });
          set.append(el('div', {class: 'version'}, version));
        }
      }
      box.append(set);
    }
    return box;
  }

  function render() {
    const focused = document.activeElement && document.activeElement.id;
    const name = el('input', {id: 'name', type: 'text', value: answers.name, autocomplete: 'off', spellcheck: 'false'});
    name.addEventListener('input', () => { answers.name = name.value.trim(); changed(false); });
    const description = el('textarea', {id: 'description', rows: 2, maxlength: 2000});
    description.value = answers.description;
    description.addEventListener('input', () => { answers.description = description.value; changed(false); });
    const profile = el('select', {id: 'profile'}, el('option', {value: '', text: 'Charger un profil…'}));
    for (const item of Object.values(profiles)) profile.append(el('option', {value: item.id, text: item.label}));
    profile.addEventListener('change', () => {
      const chosen = profiles[profile.value];
      if (!chosen) return;
      const keep = {name: answers.name, description: answers.description};
      answers = Object.assign(Model.restore(catalog, chosen.answers), keep);
      changed();
      setNotice(`Profil « ${chosen.label} » chargé : les réponses restent modifiables.`);
    });
    const mcp = Model.mcpChoices(catalog, answers);
    root.replaceChildren(
      el('section', {'aria-labelledby': 'h-project'}, el('h2', {id: 'h-project', text: 'Projet'}),
        field('Profil', profile),
        field('Nom du projet', name, '3 à 50 caractères : minuscules, chiffres et tirets.'),
        choices('Type de projet', 'type', 'radio', catalog.project_types.map(t => ({id: t.id, label: t.label})),
          id => answers.project_type === id, id => { answers.project_type = id; changed(); }),
        field('Description (facultative)', description)),
      el('section', {'aria-labelledby': 'h-tech'}, el('h2', {id: 'h-tech', text: 'Technologies'}), technologies()),
      el('section', {'aria-labelledby': 'h-agents'}, el('h2', {id: 'h-agents', text: 'Agents et sécurité'}),
        choices('Agents', 'agent', 'checkbox', catalog.agents.map(a => ({id: a.id, label: a.name})),
          id => answers.agents.includes(id),
          (id, on) => { answers.agents = on ? [...answers.agents, id] : answers.agents.filter(x => x !== id); changed(false); }),
        choices('Niveau de sécurité', 'security', 'radio', catalog.security_levels.map(level => ({id: level, label: level})),
          id => answers.security === id, id => { answers.security = id; changed(false); }),
        mcp.length ? choices('Serveurs MCP (facultatifs)', 'mcp', 'checkbox', mcp.map(s => ({id: s.id, label: s.name})),
          id => answers.mcp_servers.includes(id),
          (id, on) => { answers.mcp_servers = on ? [...answers.mcp_servers, id] : answers.mcp_servers.filter(x => x !== id); changed(false); }) : ''),
      el('p', {id: 'notice', class: 'notice', role: 'status'}),
      el('section', {'aria-labelledby': 'h-preview'}, el('h2', {id: 'h-preview', text: 'Aperçu'}),
        el('p', {id: 'validation', role: 'status', 'data-state': 'idle'}),
        el('ul', {id: 'diagnostics', 'aria-label': 'Diagnostics'}),
        el('details', {id: 'files-box'}, el('summary', {id: 'files-summary', text: 'Fichiers prévus'}), el('ul', {id: 'files'}))));
    if (focused) {
      const again = document.getElementById(focused);
      if (again) again.focus();
    }
  }

  // --- Apercu ------------------------------------------------------------------------
  function setValidation(state, text) {
    const node = document.getElementById('validation');
    if (!node) return;
    node.dataset.state = state;
    node.textContent = text;
  }

  function schedulePlan() {
    clearTimeout(timer);
    planSeq += 1; // toute reponse en vol devient ancienne
    const gaps = Model.missing(catalog, answers);
    if (gaps.length) { setValidation('idle', `À compléter : ${gaps.join(', ')}.`); return; }
    setValidation('stale', 'Aperçu en attente de la saisie…');
    timer = setTimeout(requestPlan, DEBOUNCE_MS);
  }

  async function requestPlan() {
    const seq = ++planSeq;
    setValidation('running', "Calcul de l'aperçu par le moteur…");
    const reply = await call('plan', {config: Model.config(answers)});
    if (seq !== planSeq) return;
    if (!reply.ok) { setValidation('invalid', `Moteur indisponible : ${reply.error}`); return; }
    const body = reply.body || {};
    const diagnostics = Array.isArray(body.diagnostics) ? body.diagnostics : [];
    document.getElementById('diagnostics').replaceChildren(...diagnostics.map(item =>
      el('li', {class: `diag diag-${item.severity}`}, el('strong', {text: SEVERITY[item.severity] || item.severity}), ` ${item.message}`)));
    if (reply.status !== 200 || !body.graph) {
      setValidation('invalid', body.error || 'Configuration refusée par le moteur.');
      document.getElementById('files').replaceChildren();
      return;
    }
    const files = body.graph.files;
    document.getElementById('files').replaceChildren(...files.map(file => el('li', {class: 'mono', text: file.path})));
    document.getElementById('files-summary').textContent = `Fichiers prévus (${files.length})`;
    const errors = diagnostics.filter(item => item.severity === 'error').length;
    setValidation(errors ? 'invalid' : 'valid', `Aperçu à jour : ${files.length} fichier(s)` + (errors ? `, ${errors} erreur(s) bloquante(s).` : '.'));
  }

  // --- Demarrage ---------------------------------------------------------------------
  async function init() {
    const reply = await call('catalog');
    if (!reply.ok || reply.status !== 200) {
      root.replaceChildren(el('p', {role: 'alert', text: `Forge indisponible : ${reply.error || 'catalogue refusé'}. Voir la sortie « Forge-my-Project ».`}));
      return;
    }
    catalog = reply.body;
    const state = host.getState();
    answers = Model.restore(catalog, state && state.answers);
    const list = await call('profiles');
    if (list.ok && list.status === 200) {
      for (const item of [...list.body.predefined, ...list.body.custom]) profiles[item.id] = item;
    }
    render();
    schedulePlan();
  }

  init();
}());
