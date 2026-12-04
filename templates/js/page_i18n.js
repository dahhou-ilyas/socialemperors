// Translates the pages around the game (log in, new empire) into the language of the game:
// localStorage se_lang (set by the desktop app's menu, or the game page), else the page's data-default-lang.
// Elements carry data-i18n="key" (text), data-i18n-placeholder / data-i18n-title (attributes).
(function () {
	var STRINGS = {
		fr: {
			create_save: "Créer une nouvelle partie",
			player_name: "Nom du joueur :",
			player_name_placeholder: "Empereur",
			player_name_title: "De 3 à 16 caractères : lettres, chiffres et espaces",
			name_error: "Le nom du joueur doit faire de 3 à 16 caractères et ne contenir que des lettres, des chiffres et des espaces.",
			select_avatar: "Avatar :",
			game_version: "Version du jeu",
			latest: "1.4.07 (la plus récente)",
			create_empire: "Créer l'empire",
			select_village: "Choisissez un village",
			level: "niveau",
			log_in: "Jouer",
			legacy_tip: "Astuce : la 0.9.26b contient les anciennes missions des trolls !",
			or: "Ou ",
			new_empire: "Créer un nouvel empire",
			by_team: "Par l'équipe Social Emperors"
		}
	};
	function lang() {
		var stored = null;
		try { stored = localStorage.getItem("se_lang"); } catch (e) {}
		return stored || document.documentElement.getAttribute("data-default-lang") || "en";
	}
	function apply() {
		var l = lang();
		var table = STRINGS[l];
		document.documentElement.lang = l;
		if (!table) return;
		var nodes = document.querySelectorAll("[data-i18n], [data-i18n-placeholder], [data-i18n-title]");
		for (var i = 0; i < nodes.length; i++) {
			var n = nodes[i];
			var key = n.getAttribute("data-i18n");
			if (key && table[key]) n.textContent = table[key];
			key = n.getAttribute("data-i18n-placeholder");
			if (key && table[key]) n.setAttribute("placeholder", table[key]);
			key = n.getAttribute("data-i18n-title");
			if (key && table[key]) n.setAttribute("title", table[key]);
		}
		// "<name> ~ level <n> (<xp> xp)" in the village list
		var options = document.querySelectorAll("option[data-level]");
		for (var j = 0; j < options.length; j++) {
			var o = options[j];
			o.textContent = o.getAttribute("data-name") + " ~ " + table.level + " " + o.getAttribute("data-level")
				+ " (" + o.getAttribute("data-xp") + " xp)";
		}
	}
	if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", apply);
	else apply();
})();
