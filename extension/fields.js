// What a box of a form asks for: name, e-mail, address ... or "". The same for what the model fills in (page.js) and for what he types himself (learn.js). No passwords, no cards, no identity numbers.
globalThis.__field ||= (() => {
  const AUTO = { "given-name": "first", "family-name": "last", name: "name", email: "email", tel: "phone", "street-address": "street", "address-line1": "street", "address-line2": "line2", "postal-code": "zip", "address-level2": "city", "address-level1": "state", country: "country", "country-name": "country",
    username: "user", nickname: "user", organization: "company", bday: "birth" };
  const WORDS = [["email", /e-?mail/i], ["user", /user.?name|benutzername|nom d.utilisateur|nombre de usuario|nickname|screen.?name/i], ["company", /company|organi[sz]ation|firma|entreprise|empresa/i], ["birth", /birth|geburtsdatum|naissance|nacimiento/i], ["phone", /phone|mobile|telefon|handy|téléphone|teléfono/i], ["first", /first.?name|given.?name|vorname|prénom|\bnombre\b/i], ["last", /last.?name|sur.?name|family.?name|nachname|apellido/i],
    ["line2", /address.?(?:line)?.?2|apartment|\bapt\b|suite|adresszusatz/i], ["street", /street|address|stra(?:ß|ss)e|anschrift|adresse|dirección/i], ["zip", /\bzip|post(?:al)?.?code|\bplz\b|postleitzahl/i], ["city", /\bcity|\btown|\bort\b|stadt|\bville\b|ciudad/i], ["state", /\bstate\b|region|province|bundesland/i],
    ["country", /country|\bland\b|\bpays\b|\bpaís/i], ["name", /^(?:your |full )?name\b|vor- und nachname/i]];
  const NOT = /\bcard\b|\bcvc|\bcvv|\biban\b|account.?n|routing|passw|passcode|\bpin\b|\bssn\b|social.?security|tax.?id|search|one.?time|security.?code|\bcode\b(?<!post(?:al)?.?code|zip.?code)/i;
  return (el, said) => {
    if (["password", "hidden", "search", "file", "checkbox", "radio"].includes(el.type) || /^cc-|password|one-time/.test(el.autocomplete || "")) return "";
    const auto = String(el.getAttribute("autocomplete") || "").trim().split(/\s+/).pop(), names = `${el.name || ""} ${el.id || ""}`;
    if (NOT.test(`${said} ${names}`)) return "";
    return AUTO[auto] || (WORDS.find(([, w]) => w.test(said)) || WORDS.find(([, w]) => w.test(names)) || [""])[0];
  };
})();
true;
