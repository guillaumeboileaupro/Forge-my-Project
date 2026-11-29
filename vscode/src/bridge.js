// @ts-check
'use strict';
// Passerelle entre la vue integree et le moteur (LT01-04). La vue n'a aucun acces reseau : elle envoie des
// messages `{id, route}` ; seules les routes en lecture listees ici sont relayees, avec le jeton de session.
// Ecriture, archive et reseau tiers arrivent avec LT01-05 et LT01-06, chacun ajoute explicitement.

const ROUTES = {
  catalog: {method: 'GET', path: '/api/catalog'},
  plan: {method: 'POST', path: '/api/plan', body: true},
  profiles: {method: 'GET', path: '/api/profiles'},
  answers: {method: 'POST', path: '/api/answers/validate', body: true},
};

/**
 * Traite un message de la vue ; retourne la reponse a poster, ou null si le message est ignore.
 * @param {any} message
 * @param {() => Promise<any>} getEngine moteur demarre a la demande
 */
async function handle(message, getEngine) {
  if (!message || typeof message !== 'object' || message.type !== 'request' || !Number.isInteger(message.id)) return null;
  const reply = (payload) => Object.assign({type: 'reply', id: message.id}, payload);
  const route = Object.prototype.hasOwnProperty.call(ROUTES, message.route) ? ROUTES[message.route] : null;
  if (!route) return reply({ok: false, error: `Action non autorisée : ${String(message.route).slice(0, 40)}`});
  if (route.body && (!message.body || typeof message.body !== 'object')) return reply({ok: false, error: 'Requête sans contenu.'});
  try {
    const engine = await getEngine();
    const response = await engine.request(route.method, route.path, route.body ? message.body : undefined);
    return reply({ok: true, status: response.status, body: response.body});
  } catch (error) {
    return reply({ok: false, error: error && error.message ? error.message : 'moteur indisponible'});
  }
}

module.exports = {handle, ROUTES};
