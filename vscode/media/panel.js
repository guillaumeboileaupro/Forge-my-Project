// @ts-check
'use strict';
// Vue integree « Forge » (LT01-04) : rendu du questionnaire, apercu du plan et diagnostics. Aucun acces reseau :
// chaque requete est un message vers l'extension (passerelle). Textes inseres par textContent uniquement.
// LT01-05 : apercu et diff des fichiers, validation, comparaison avec le workspace, decisions de conflit et
// ecriture ; la destination et la confirmation finale appartiennent a l'extension, jamais a cette vue.
(function () {
  // @ts-ignore fourni par VS Code dans la vue integree
  const host = acquireVsCodeApi();
  // @ts-ignore charge par model.js
  const Model = window.ForgeModel;
  const DEBOUNCE_MS = 400;
  const SEVERITY = {error: 'erreur', warning: 'avertissement', info: 'info'};
  const STATUS = {new: 'nouveau', identical: 'identique', conflict: 'conflit', blocked: 'bloqué'};
  const ACTIONS = [['keep', 'Conserver le fichier du workspace'], ['replace', 'Remplacer (sauvegarde)'],
    ['auto', 'Fusion automatique']];
  const OPERATIONS = {created: 'créé', replaced: 'remplacé', merged: 'fusionné', kept: 'conservé', identical: 'identique',
    'rolled-back': 'annulé'};
  let plan = null; // derniere reponse /api/plan appliquee (contenus, controles NON VERIFIE)
  let comparison = null; // derniere comparaison du workspace (jeton, entrees)
  let assessment = null; // controles NON VERIFIE a confirmer
  let decisions = {};
  let busy = false;
  // LT01-06 : options en ligne appliquees au plan courant (null = hors ligne), skills candidats et controles.
  let online = null;
  let candidates = [];
  let skillDecisions = {};
  let skillChecks = {};
  let skillsBusy = false;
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
    resetWrite('Configuration modifiée : comparer à nouveau avant d\'écrire.');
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
        el('details', {id: 'files-box'}, el('summary', {id: 'files-summary', text: 'Fichiers prévus'}), el('ul', {id: 'files'}))),
      onlineSection(), skillsSection(), writeSection(), protectionSection());
    if (plan) { renderFiles(); renderAssessment(); renderOnline(); }
    renderSkills();
    updateWrite();
    if (focused) {
      const again = document.getElementById(focused);
      if (again) again.focus();
    }
  }

  // --- Ecriture dans le workspace (LT01-05) -------------------------------------------
  function writeSection() {
    const compare = el('button', {type: 'button', id: 'write-compare', text: 'Valider et comparer avec le workspace'});
    compare.addEventListener('click', compareWorkspace);
    const apply = el('button', {type: 'button', id: 'write-apply', class: 'primary', text: 'Écrire dans le workspace'});
    apply.addEventListener('click', applyWrite);
    return el('section', {'aria-labelledby': 'h-write'}, el('h2', {id: 'h-write', text: 'Écriture dans le workspace'}),
      el('p', {class: 'hint', text: "Rien n'est écrit avant la comparaison, vos décisions et la confirmation de VS Code. "
        + 'Les fichiers remplacés sont sauvegardés dans .forge-backup/.'}),
      el('div', {id: 'unverified'}), compare, el('p', {id: 'write-status', role: 'status'}),
      el('ul', {id: 'entries', 'aria-label': 'Comparaison avec le workspace'}), apply,
      el('ul', {id: 'write-report', 'aria-label': "Rapport d'écriture"}));
  }

  function setWriteStatus(text) {
    const node = document.getElementById('write-status');
    if (node) node.textContent = text;
  }

  const items = () => (assessment ? assessment.items : []);
  const blocking = () => Boolean(assessment && assessment.blocking.length);
  const acknowledged = () => !items().length || (!blocking() && Boolean(document.getElementById('ack') && document.getElementById('ack').checked));

  function resetWrite(message) {
    const had = comparison !== null;
    comparison = null;
    decisions = {};
    const entries = document.getElementById('entries');
    if (entries) entries.replaceChildren();
    if (had && message) setWriteStatus(message);
    updateWrite();
  }

  function updateWrite() {
    const compare = document.getElementById('write-compare');
    const apply = document.getElementById('write-apply');
    if (!compare || !apply) return;
    const ready = Boolean(plan) && document.getElementById('validation').dataset.state === 'valid';
    compare.disabled = busy || !ready || blocking() || !acknowledged();
    const run = document.getElementById('online-run');
    if (run) {
      const asked = document.getElementById('net-verify').checked || document.getElementById('net-skills').checked;
      run.disabled = busy || Model.missing(catalog, answers).length > 0 || !asked;
    }
    const pending = comparison ? comparison.entries.filter(e => e.status === 'conflict' && !decisions[e.path]).length : 0;
    apply.disabled = busy || !comparison || pending > 0 || comparison.summary.blocked > 0 || !comparison.destination.writable || !acknowledged();
  }

  function renderAssessment() {
    const box = document.getElementById('unverified');
    box.replaceChildren();
    if (!items().length) return;
    box.append(el('p', {text: `Contrôles à confirmer : ${assessment.counts.non_verifie} NON VERIFIE, ${assessment.counts.avertissements} avertissement(s).`}),
      el('ul', {}, ...assessment.items.map(item => el('li', {class: item.critical ? 'diag-error' : 'diag-warning'},
        el('strong', {text: `${item.status}${item.critical ? ' - CRITIQUE' : ''}`}), ` ${item.name} — ${item.reason}`))));
    if (blocking()) {
      box.append(el('p', {class: 'error', text: `Écriture bloquée : ${assessment.blocking.length} contrôle(s) critique(s) NON VERIFIE.`}));
      return;
    }
    const ack = el('input', {type: 'checkbox', id: 'ack'});
    ack.addEventListener('change', () => { resetWrite(''); updateWrite(); });
    box.append(el('label', {class: 'choice', for: 'ack'}, ack,
      ` J'ai lu ces ${assessment.items.length} élément(s) : ils restent NON VERIFIE, la confirmation ne vaut pas réussite.`));
  }

  function renderFiles() {
    const files = plan.graph.files;
    document.getElementById('files').replaceChildren(...files.map(file => {
      const button = el('button', {type: 'button', class: 'link mono', 'data-path': file.path, text: file.path,
                                   'aria-label': `Ouvrir l'aperçu de ${file.path}`});
      button.addEventListener('click', () => host.postMessage({type: 'show', path: file.path, content: plan.contents[file.path]}));
      return el('li', {}, button);
    }));
    document.getElementById('files-summary').textContent = `Fichiers prévus (${files.length})`;
  }

  function files() {
    return Object.assign({}, plan.contents);
  }

  const flags = () => ({verify: Boolean(online && online.verify), skills: Boolean(online && online.skills)});

  // --- Controles en ligne (LT01-06) --------------------------------------------------
  function onlineSection() {
    const verify = el('input', {type: 'checkbox', id: 'net-verify'});
    const skills = el('input', {type: 'checkbox', id: 'net-skills'});
    const run = el('button', {type: 'button', id: 'online-run', text: 'Vérifier en ligne'});
    run.addEventListener('click', () => {
      clearTimeout(timer);
      requestPlan({verify: verify.checked, skills: skills.checked});
    });
    for (const box of [verify, skills]) box.addEventListener('change', updateWrite);
    return el('section', {'aria-labelledby': 'h-online'}, el('h2', {id: 'h-online', text: 'Contrôles en ligne'}),
      el('p', {class: 'hint', text: 'Facultatifs et explicites : aucune requête réseau sans ce bouton.'}),
      el('label', {class: 'choice', for: 'net-verify'}, verify, ' Packages, versions, vulnérabilités et serveurs MCP (PyPI, npm, OSV, registre MCP)'),
      el('label', {class: 'choice', for: 'net-skills'}, skills, ' Récupérer les skills (my-skills et skills approuvés, GitHub)'),
      run, el('p', {id: 'online-mode', class: 'hint'}), el('ul', {id: 'online-report', 'aria-label': 'Résultats des contrôles'}));
  }

  function renderOnline() {
    const mode = document.getElementById('online-mode');
    const report = document.getElementById('online-report');
    if (!mode || !plan) return;
    mode.textContent = online ? `Plan vérifié en ligne (${[online.verify && 'packages et registres', online.skills && 'skills'].filter(Boolean).join(', ')}).`
      : 'Plan calculé hors ligne : les sources tierces restent NON VERIFIE.';
    const checks = plan.verification || plan.api || [];
    report.replaceChildren(...checks.map(item => el('li', {class: item.status === 'FAIL' ? 'diag-error' : item.status === 'PASS' ? '' : 'diag-warning'},
      el('strong', {text: item.status}), ` ${item.kind ? `${item.kind} ` : ''}${item.subject} : ${item.message}`)));
  }

  // --- Skills externes (LT01-06) -----------------------------------------------------
  function skillsSection() {
    const search = el('button', {type: 'button', id: 'skills-search', text: 'Rechercher des skills (GitHub)'});
    search.addEventListener('click', () => findSkills(false));
    const refresh = el('button', {type: 'button', id: 'skills-refresh', text: 'Relancer sans le cache'});
    refresh.addEventListener('click', () => findSkills(true));
    const verify = el('button', {type: 'button', id: 'skills-verify', text: 'Vérifier les approbations (GitHub)'});
    verify.addEventListener('click', verifySkills);
    return el('section', {'aria-labelledby': 'h-skills'}, el('h2', {id: 'h-skills', text: 'Skills externes'}),
      el('p', {class: 'hint', text: "Aucun skill n'est copié sans votre approbation ; scripts, binaires et exécutables ne sont jamais copiés ni exécutés."}),
      el('div', {class: 'row'}, search, refresh), el('p', {id: 'skills-status', role: 'status'}),
      el('ul', {id: 'skills-candidates', 'aria-label': 'Skills candidats'}),
      el('h3', {id: 'h-approved', text: 'Skills approuvés'}), el('ul', {id: 'skills-approved', 'aria-labelledby': 'h-approved'}), verify);
  }

  function setSkillsStatus(text) {
    const node = document.getElementById('skills-status');
    if (node) node.textContent = text;
  }

  function reviewLink(item) {
    const where = [item.path, item.name].filter(part => part && part !== '.').join('/');
    const href = `https://github.com/${encodeURI(item.repository)}/tree/${encodeURIComponent(item.commit)}/${encodeURI(where)}`;
    return el('a', {href, text: `Examiner « ${item.name} » sur GitHub`});
  }

  function decideSkill(candidate, decision) {
    const key = Model.skillKey(candidate);
    if (decision === 'approved') {
      const clash = answers.external_skills.find(item => item.name === candidate.name && Model.skillKey(item) !== key);
      if (clash) { setSkillsStatus(`Un skill « ${candidate.name} » est déjà approuvé (${clash.repository}) : retirer d'abord cette approbation.`); return; }
      const approval = Model.approval(candidate.approval);
      if (!approval) { setSkillsStatus('Approbation illisible : relancer la recherche.'); return; }
      answers.external_skills = [...answers.external_skills, approval];
      skillChecks[key] = 'approuvé dans cette session';
    } else {
      answers.external_skills = answers.external_skills.filter(item => Model.skillKey(item) !== key);
      delete skillChecks[key];
    }
    skillDecisions[key] = decision;
    setSkillsStatus(`Skill « ${candidate.name} » ${decision === 'approved' ? 'approuvé' : 'refusé : il ne sera pas copié'}.`);
    renderSkills();
    changed(false);
  }

  function renderSkills() {
    const list = document.getElementById('skills-candidates');
    if (!list) return;
    list.replaceChildren(...candidates.map((candidate, index) => {
      const key = Model.skillKey(candidate);
      const decision = answers.external_skills.some(item => Model.skillKey(item) === key) ? 'approved' : skillDecisions[key];
      const approve = el('button', {type: 'button', 'data-action': 'approve', text: 'Approuver', 'aria-label': `Approuver ${candidate.name}`,
                                    disabled: decision === 'approved' || skillsBusy});
      const refuse = el('button', {type: 'button', 'data-action': 'refuse', text: 'Refuser', 'aria-label': `Refuser ${candidate.name}`,
                                   disabled: decision === 'refused' || skillsBusy});
      const item = el('li', {'data-skill': candidate.name},
        el('strong', {text: candidate.name}), ` — ${candidate.recognized ? 'source reconnue' : 'source NON reconnue'}`,
        el('p', {class: 'hint', text: `${candidate.description || '(sans description)'} · ${candidate.repository}/${candidate.path} @ ${candidate.commit.slice(0, 12)}`
          + ` · copiés : ${candidate.copied_files.join(', ') || 'aucun'} · ignorés : ${candidate.ignored_files.join(', ') || 'aucun'}`}),
        reviewLink(candidate));
      if (!candidate.recognized && decision !== 'approved') {
        // Pas de boite de dialogue dans une vue integree : l'examen est confirme par une case explicite.
        const reviewed = el('input', {type: 'checkbox', id: `reviewed-${index}`});
        approve.disabled = true;
        reviewed.addEventListener('change', () => { approve.disabled = !reviewed.checked || skillsBusy; });
        item.append(el('label', {class: 'choice', for: reviewed.id}, reviewed, " J'ai examiné tout le contenu de ce skill"));
      }
      approve.addEventListener('click', () => decideSkill(candidate, 'approved'));
      refuse.addEventListener('click', () => decideSkill(candidate, 'refused'));
      item.append(el('div', {class: 'row'}, approve, refuse),
        el('p', {class: 'hint decision', text: decision === 'approved' ? 'Approuvé' : decision === 'refused' ? 'Refusé' : 'En attente de décision'}));
      return item;
    }));
    document.getElementById('skills-approved').replaceChildren(...answers.external_skills.map(approval => {
      const key = Model.skillKey(approval);
      const withdraw = el('button', {type: 'button', text: "Retirer l'approbation", 'aria-label': `Retirer l'approbation de ${approval.name}`});
      withdraw.addEventListener('click', () => decideSkill(approval, 'refused'));
      return el('li', {'data-approved': approval.name}, el('strong', {text: approval.name}),
        el('span', {class: 'hint', 'data-status': skillChecks[key] || 'non vérifiée', text: ` — ${skillChecks[key] || 'non vérifiée depuis le chargement'}`}),
        el('p', {class: 'hint mono', text: `${approval.repository}/${approval.path} @ ${approval.commit.slice(0, 12)}`}), reviewLink(approval), withdraw);
    }));
    document.getElementById('skills-verify').disabled = skillsBusy || !answers.external_skills.length;
    for (const id of ['skills-search', 'skills-refresh']) document.getElementById(id).disabled = skillsBusy;
  }

  async function findSkills(refresh) {
    if (Model.missing(catalog, answers).length) { setSkillsStatus('Compléter le questionnaire avant la recherche.'); return; }
    skillsBusy = true;
    renderSkills();
    setSkillsStatus('Recherche de skills en cours (GitHub)…');
    const reply = await call('skillsSearch', {config: Object.assign(Model.config(answers), {external_skills: []}), refresh});
    skillsBusy = false;
    if (!reply.ok || reply.status !== 200 || !reply.body.ok) {
      setSkillsStatus(`Recherche impossible : ${reply.error || (reply.body && reply.body.error) || 'refusée'}`);
    } else {
      candidates = reply.body.candidates;
      const cache = reply.body.cache || {};
      setSkillsStatus(`${candidates.length} skill(s) candidat(s) : examiner puis approuver ou refuser.`
        + (cache.hit ? ' Résultats du cache : « Relancer sans le cache » pour interroger GitHub.' : ''));
    }
    renderSkills();
  }

  async function verifySkills() {
    skillsBusy = true;
    renderSkills();
    setSkillsStatus('Vérification des approbations (GitHub)…');
    const reply = await call('skillsVerify', {approvals: answers.external_skills});
    skillsBusy = false;
    if (!reply.ok || reply.status !== 200) {
      setSkillsStatus(`Vérification impossible : ${reply.error || (reply.body && reply.body.error) || 'refusée'}`);
    } else {
      for (const check of reply.body.checks) skillChecks[Model.skillKey(check)] = check.status;
      setSkillsStatus(reply.body.ok ? 'Approbations vérifiées : contenus inchangés.'
        : "Au moins une approbation n'est pas vérifiée ou le skill a changé : retirer ou examiner à nouveau.");
    }
    renderSkills();
  }

  // --- Protection de branche GitHub (LT01-06) ----------------------------------------
  function protectionSection() {
    const repository = el('input', {type: 'text', id: 'gh-repository', autocomplete: 'off', spellcheck: 'false', placeholder: 'organisation/projet'});
    const branch = el('input', {type: 'text', id: 'gh-branch', autocomplete: 'off', spellcheck: 'false', value: 'main'});
    const prepare = el('button', {type: 'button', id: 'gh-prepare', text: 'Vérifier et préparer la commande'});
    const command = el('textarea', {id: 'gh-command', rows: 8, readonly: true, spellcheck: 'false', 'aria-label': 'Commande à relire puis exécuter manuellement'});
    const copy = el('button', {type: 'button', id: 'gh-copy', text: 'Copier la commande', disabled: true});
    const summary = el('ul', {id: 'gh-summary'});
    const status = el('p', {id: 'gh-status', role: 'status'});
    prepare.addEventListener('click', async () => {
      prepare.disabled = true;
      command.value = '';
      copy.disabled = true;
      summary.replaceChildren();
      status.textContent = 'Inspection GitHub en lecture seule…';
      const reply = await call('protection', {repository: repository.value.trim(), branch: branch.value.trim()});
      prepare.disabled = false;
      const body = reply.body || {};
      if (!reply.ok || reply.status !== 200 || !body.ok) {
        status.textContent = `Protection de branche non préparée : ${reply.error || body.error || 'inspection impossible'}`;
        return;
      }
      summary.replaceChildren(
        el('li', {text: `${body.repository} — ${body.branch} — tête ${body.head_sha}`}),
        el('li', {text: `Permission requise : ${body.required_permission} (${body.can_apply ? 'observée' : 'NON observée'})`}),
        el('li', {text: `Contrôles obligatoires proposés : ${body.required_checks.join(', ') || 'aucun'}`}),
        ...body.warnings.map(text => el('li', {class: 'diag-warning', text})));
      command.value = body.command || '';
      copy.disabled = !body.command;
      status.textContent = body.command ? 'Commande préparée, jamais exécutée par Forge : la relire puis l\'exécuter vous-même.'
        : 'Commande non générée tant que les contrôles requis ne sont pas vérifiés.';
    });
    copy.addEventListener('click', () => {
      host.postMessage({type: 'copy', text: command.value});
      status.textContent = 'Commande copiée. Elle reste à relire et à exécuter manuellement.';
    });
    return el('section', {'aria-labelledby': 'h-protection'}, el('h2', {id: 'h-protection', text: 'Protection de branche GitHub'}),
      el('details', {id: 'protection-box'}, el('summary', {text: 'Préparer une commande (lecture seule)'}),
        field('Dépôt GitHub (owner/repository)', repository), field('Branche', branch), prepare, summary, command, copy, status));
  }

  async function compareWorkspace() {
    busy = true;
    updateWrite();
    setWriteStatus('Validation des contenus puis comparaison avec le workspace (aucune écriture)…');
    const snapshot = Model.config(answers);
    const validated = await call('validate', Object.assign({config: snapshot, files: files()}, flags()));
    if (!validated.ok || validated.status !== 200) {
      busy = false;
      setWriteStatus(`Validation refusée : ${validated.error || (validated.body && validated.body.error) || 'contenus refusés'}`);
      updateWrite();
      return;
    }
    const reply = await call('compare', Object.assign({config: snapshot, files: files()}, flags()));
    busy = false;
    if (!reply.ok || reply.status !== 200) {
      setWriteStatus(`Comparaison refusée : ${reply.error || (reply.body && reply.body.error) || 'workspace refusé'}`);
      updateWrite();
      return;
    }
    const next = reply.body.unverified;
    if (next && (!assessment || next.token !== assessment.token || next.items.length !== assessment.items.length)) {
      assessment = next;
      renderAssessment();
      setWriteStatus('Les contrôles régénérés ont changé : relire la liste, confirmer puis comparer à nouveau.');
      updateWrite();
      return;
    }
    comparison = reply.body;
    decisions = {};
    renderEntries();
    const s = comparison.summary;
    setWriteStatus(`${comparison.destination.exists ? 'Workspace existant' : 'Nouveau dossier'}`
      + `${comparison.destination.writable ? '' : ' (NON accessible en écriture)'} : ${s.new} nouveau(x), ${s.identical} identique(s), `
      + `${s.conflict} conflit(s), ${s.blocked} bloqué(s). Aucune écriture effectuée.`);
    updateWrite();
  }

  function renderEntries() {
    document.getElementById('entries').replaceChildren(...comparison.entries.map((entry, index) => {
      const item = el('li', {'data-entry': entry.path, 'data-status': entry.status},
        el('span', {class: 'mono', text: entry.path}), ` — ${STATUS[entry.status] || entry.status}`);
      if (entry.status === 'conflict') {
        const set = el('fieldset', {}, el('legend', {text: `Décision pour ${entry.path}`}));
        for (const [value, label] of ACTIONS) {
          if (value === 'auto' && entry.auto_merge === null) continue;
          const input = el('input', {type: 'radio', name: `decision-${index}`, value, id: `decision-${index}-${value}`});
          input.addEventListener('change', () => { decisions[entry.path] = {action: value}; updateWrite(); });
          set.append(el('label', {class: 'choice', for: input.id}, input, ` ${label}`));
        }
        const diff = el('button', {type: 'button', class: 'link', text: 'Voir le diff', 'aria-label': `Voir le diff de ${entry.path}`});
        diff.addEventListener('click', () => host.postMessage({type: 'diff', path: entry.path, content: plan.contents[entry.path]}));
        item.append(set, diff);
      }
      return item;
    }));
  }

  async function applyWrite() {
    busy = true;
    updateWrite();
    setWriteStatus('Confirmation demandée par VS Code…');
    const reply = await call('apply', Object.assign({config: Model.config(answers), files: files(), token: comparison.token,
      decisions, confirm: true, acknowledge: items().length ? assessment.token : undefined}, flags()));
    busy = false;
    if (reply.cancelled) { setWriteStatus(reply.error); updateWrite(); return; }
    const body = reply.body || {};
    if (reply.ok && reply.status === 200) {
      const operations = body.report.operations || [];
      document.getElementById('write-report').replaceChildren(...operations.map(op =>
        el('li', {'data-op': op.action, text: `${OPERATIONS[op.action] || op.action} : ${op.path}`})));
      resetWrite('');
      setWriteStatus(`Écriture terminée dans le workspace : ${operations.length} opération(s).`
        + (body.report.backup ? ` Sauvegarde : ${body.report.backup}.` : ''));
      return;
    }
    if (reply.status === 409 && body.confirmation_required) {
      assessment = body.unverified;
      renderAssessment();
    }
    resetWrite('');
    setWriteStatus(`Écriture refusée : ${reply.error || body.error || 'erreur inconnue'} Aucune modification conservée.`);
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
    updateWrite();
    timer = setTimeout(requestPlan, DEBOUNCE_MS);
  }

  async function requestPlan(requested) {
    const seq = ++planSeq;
    const asked = requested && (requested.verify || requested.skills) ? {verify: Boolean(requested.verify), skills: Boolean(requested.skills)} : null;
    setValidation('running', asked ? 'Vérification en ligne par le moteur (réseau)…' : "Calcul de l'aperçu par le moteur…");
    resetWrite('');
    const reply = await call('plan', Object.assign({config: Model.config(answers)}, asked || {}));
    if (seq !== planSeq) return;
    if (!reply.ok) { setValidation('invalid', `Moteur indisponible : ${reply.error}`); return; }
    const body = reply.body || {};
    const diagnostics = Array.isArray(body.diagnostics) ? body.diagnostics : [];
    document.getElementById('diagnostics').replaceChildren(...diagnostics.map(item =>
      el('li', {class: `diag diag-${item.severity}`}, el('strong', {text: SEVERITY[item.severity] || item.severity}), ` ${item.message}`)));
    if (reply.status !== 200 || !body.graph) {
      plan = null;
      setValidation('invalid', body.error || 'Configuration refusée par le moteur.');
      document.getElementById('files').replaceChildren();
      updateWrite();
      return;
    }
    plan = body;
    online = asked; // une verification en ligne ne vaut que pour le plan verifie ; tout recalcul la retire
    renderOnline();
    const same = assessment && body.unverified && assessment.token === body.unverified.token;
    if (!same) { assessment = body.unverified || null; renderAssessment(); }
    renderFiles();
    const errors = diagnostics.filter(item => item.severity === 'error').length;
    setValidation(errors ? 'invalid' : 'valid', `Aperçu à jour : ${plan.graph.files.length} fichier(s)` + (errors ? `, ${errors} erreur(s) bloquante(s).` : '.'));
    updateWrite();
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
