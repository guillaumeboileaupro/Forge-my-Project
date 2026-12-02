// @ts-check
'use strict';
// Passerelle entre la vue integree et le moteur (LT01-04, LT01-05). La vue n'a aucun acces reseau et n'est pas
// une source de confiance : elle envoie des messages `{id, route, body}` ; seules les routes listees ici sont
// relayees, avec le jeton de session. Pour la comparaison et l'ecriture, la destination est toujours le
// workspace, fixee par l'extension ; l'ecriture exige en plus une confirmation modale de VS Code. LT01-06 : skills
// externes, verification en ligne (options verify et skills transmises telles quelles au moteur) et preparation
// de la commande de protection de branche (jamais executee).

const ROUTES = {
  catalog: {method: 'GET', path: '/api/catalog'},
  plan: {method: 'POST', path: '/api/plan', body: true},
  profiles: {method: 'GET', path: '/api/profiles'},
  answers: {method: 'POST', path: '/api/answers/validate', body: true},
  validate: {method: 'POST', path: '/api/files/validate', body: true},
  compare: {method: 'POST', path: '/api/write/compare', body: true, destination: true},
  apply: {method: 'POST', path: '/api/write/apply', body: true, destination: true, confirm: true},
  // LT01-06 : actions reseau explicites (GitHub en lecture), jamais declenchees sans clic de l'utilisateur.
  skillsSearch: {method: 'POST', path: '/api/skills/search', body: true},
  skillsVerify: {method: 'POST', path: '/api/skills/verify', body: true},
  protection: {method: 'POST', path: '/api/github/protection/prepare', body: true},
};

/**
 * Traite un message de la vue ; retourne la reponse a poster, ou null si le message est ignore.
 * @param {any} message
 * @param {() => Promise<any>} getEngine moteur demarre a la demande
 * @param {{workspace?: (engine: any) => string, confirm?: (body: any) => Promise<boolean>}} [options]
 *   workspace : destination pour le moteur demarre (son workspace reel), chaine vide si aucune
 */
async function handle(message, getEngine, options = {}) {
  if (!message || typeof message !== 'object' || message.type !== 'request' || !Number.isInteger(message.id)) return null;
  const reply = (payload) => Object.assign({type: 'reply', id: message.id}, payload);
  const route = Object.prototype.hasOwnProperty.call(ROUTES, message.route) ? ROUTES[message.route] : null;
  if (!route) return reply({ok: false, error: `Action non autorisée : ${String(message.route).slice(0, 40)}`});
  if (route.body && (!message.body || typeof message.body !== 'object' || Array.isArray(message.body))) {
    return reply({ok: false, error: 'Requête sans contenu.'});
  }
  let body = route.body ? message.body : undefined;
  if (route.destination && Object.prototype.hasOwnProperty.call(body, 'destination')) {
    return reply({ok: false, error: "Destination refusée : elle est fixée par l'extension (workspace)."});
  }
  let engine;
  try {
    engine = await getEngine();
  } catch (error) {
    return reply({ok: false, error: error && error.message ? error.message : 'moteur indisponible'});
  }
  if (route.destination) {
    // Destination prise sur le moteur effectivement utilise (workspace reel de son demarrage), jamais avant.
    const workspace = options.workspace ? options.workspace(engine) : '';
    if (!workspace) return reply({ok: false, error: 'Aucun dossier de workspace ouvert.'});
    body = Object.assign({}, body, {destination: workspace});
  }
  if (route.confirm) {
    if (body.confirm !== true || !options.confirm || !(await options.confirm(body))) {
      return reply({ok: false, cancelled: true, error: 'Écriture annulée : aucune modification.'});
    }
  }
  try {
    const response = await engine.request(route.method, route.path, body);
    return reply({ok: true, status: response.status, body: response.body});
  } catch (error) {
    return reply({ok: false, error: error && error.message ? error.message : 'moteur indisponible'});
  }
}

module.exports = {handle, ROUTES};
