// FireWatch login theme: the two accessibility repairs a stylesheet cannot make
// (V1-D-04, measured 2026-11-30 on Keycloak 26.5.7).
//
// 1. WCAG 1.3.5 Identify Input Purpose. Keycloak names the purpose of only the
//    `username` and `email` profile attributes (AbstractUserProfileBean.Attribute
//    #getAutocomplete); first and last name render with no token, on the
//    registration page and on the update-profile required action alike.
// 2. WCAG 2.4.2 Page Titled. The parent template titles every page with the same
//    `loginTitle` message. The message is the honest fallback for every page
//    («Acceso a FireWatch»); here the title follows the page's own heading, so the
//    registration page is titled as registration.
//
// No template is overridden, nothing is fetched and nothing is inline: the file is
// served from the theme's own resources under the deployment's CSP.
(function () {
  'use strict';

  var purposes = { firstName: 'given-name', lastName: 'family-name' };

  function apply() {
    Object.keys(purposes).forEach(function (id) {
      var field = document.getElementById(id);
      if (field && !field.getAttribute('autocomplete')) field.setAttribute('autocomplete', purposes[id]);
    });
    var heading = document.getElementById('kc-page-title');
    var text = heading ? heading.textContent.replace(/\s+/g, ' ').trim() : '';
    if (text) document.title = /FireWatch/.test(text) ? text : text + ' · FireWatch';
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', apply);
  else apply();
})();
