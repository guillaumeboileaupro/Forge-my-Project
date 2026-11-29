// @ts-check
'use strict';
// Modele du questionnaire de la vue laterale (LT01-04) : reponses, regles d'affichage deduites du catalogue
// (prerequis, conflits, versions, serveurs MCP), configuration envoyee au moteur. Aucune autorite : le
// serveur revalide tout. Sans DOM ni API VS Code : partage par la vue integree et les tests Node.
(function (root) {
  const NAME = /^[a-z][a-z0-9-]{1,48}[a-z0-9]$/;
  const APPROVAL_FIELDS = ['repository', 'commit', 'path', 'name', 'digest']; // forge/config/spec.py
  const MAX_EXTERNAL_SKILLS = 20;

  function blankAnswers(catalog) {
    return {name: '', description: '', project_type: '', technologies: [], versions: {}, agents: [],
            security: catalog ? catalog.security_levels[0] : 'strict', mcp_servers: [], external_skills: []};
  }

  const tech = (catalog, id) => catalog.technologies.find(item => item.id === id);

  /** Proposee si chaque groupe de prerequis est satisfait par la selection. */
  function available(catalog, answers, item) {
    return item.requires.every(group => group.some(id => answers.technologies.includes(id)));
  }

  /** Technologie deja choisie en conflit avec `item`, ou undefined. */
  function conflictWith(catalog, answers, item) {
    return answers.technologies.find(id => id !== item.id
      && (item.conflicts.includes(id) || ((tech(catalog, id) || {conflicts: []}).conflicts.includes(item.id))));
  }

  function mcpChoices(catalog, answers) {
    return catalog.mcp_servers.filter(server => server.project_types.includes(answers.project_type));
  }

  /** Retire les reponses devenues invalides ; complete les versions ; retourne les libelles retires. */
  function prune(catalog, answers) {
    const removed = [];
    let changed = true;
    while (changed) {
      changed = false;
      for (const id of [...answers.technologies]) {
        const item = tech(catalog, id);
        if (!item || !available(catalog, answers, item)) {
          answers.technologies = answers.technologies.filter(other => other !== id);
          removed.push(item ? item.name : id);
          changed = true;
        }
      }
    }
    for (const id of Object.keys(answers.versions)) {
      const item = tech(catalog, id);
      if (!answers.technologies.includes(id) || !item || !item.versions.includes(answers.versions[id])) delete answers.versions[id];
    }
    for (const id of answers.technologies) {
      const item = tech(catalog, id);
      if (item && item.versions.length && !answers.versions[id]) answers.versions[id] = item.preferred || item.versions[0];
    }
    const allowed = new Set(mcpChoices(catalog, answers).map(server => server.id));
    for (const id of answers.mcp_servers.filter(server => !allowed.has(server))) removed.push(`serveur MCP ${id}`);
    answers.mcp_servers = answers.mcp_servers.filter(id => allowed.has(id));
    if (!catalog.security_levels.includes(answers.security)) answers.security = catalog.security_levels[0];
    return removed;
  }

  /** Configuration du moteur (schema 1), copie independante des reponses. */
  function config(answers) {
    return {
      schema_version: 1, name: answers.name, description: answers.description, project_type: answers.project_type,
      architecture: '', technologies: [...answers.technologies], versions: {...answers.versions},
      agents: [...answers.agents], security: answers.security, options: {mcp: answers.mcp_servers.length > 0},
      mcp_servers: [...answers.mcp_servers], external_skills: answers.external_skills.map(item => Object.assign({}, item)),
    };
  }

  /** Ce qui manque avant de pouvoir calculer l'apercu (liste vide : pret). */
  function missing(catalog, answers) {
    const gaps = [];
    if (!NAME.test(answers.name)) gaps.push('nom de projet (3 à 50 caractères : minuscules, chiffres, tirets)');
    if (!answers.project_type) gaps.push('type de projet');
    if (!answers.technologies.some(id => (tech(catalog, id) || {}).category === 'language')) gaps.push('au moins un langage');
    if (!answers.agents.length) gaps.push('au moins un agent');
    return gaps;
  }

  /** Approbation de skill bien formee (les cinq champs textuels exacts), copiee, ou null. */
  function approval(item) {
    if (!item || typeof item !== 'object' || Array.isArray(item)) return null;
    const keys = Object.keys(item).sort();
    if (keys.join() !== [...APPROVAL_FIELDS].sort().join() || !APPROVAL_FIELDS.every(key => typeof item[key] === 'string')) return null;
    return Object.fromEntries(APPROVAL_FIELDS.map(key => [key, item[key]]));
  }

  /** Reponses restaurees (etat de la vue, profil) : seuls les champs connus, valeurs copiees, puis prune. */
  function restore(catalog, saved) {
    const answers = blankAnswers(catalog);
    if (saved && typeof saved === 'object') {
      answers.external_skills = (Array.isArray(saved.external_skills) ? saved.external_skills : [])
        .map(approval).filter(Boolean).slice(0, MAX_EXTERNAL_SKILLS);
      for (const key of Object.keys(answers)) {
        if (key === 'external_skills') continue;
        const value = saved[key];
        if (value === undefined || typeof value !== typeof answers[key] || Array.isArray(value) !== Array.isArray(answers[key])) continue;
        answers[key] = Array.isArray(value) ? value.filter(item => typeof item === 'string')
          : typeof value === 'object' ? Object.fromEntries(Object.entries(value).filter(([, v]) => typeof v === 'string')) : value;
      }
    }
    prune(catalog, answers);
    return answers;
  }

  /** Cle d'identite d'un skill (candidat ou approbation). */
  const skillKey = item => [item.repository, item.path, item.name, item.commit].join('|');

  const api = {NAME, APPROVAL_FIELDS, blankAnswers, available, conflictWith, mcpChoices, prune, config, missing, restore,
               approval, skillKey};
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.ForgeModel = api;
}(typeof self !== 'undefined' ? self : this));
