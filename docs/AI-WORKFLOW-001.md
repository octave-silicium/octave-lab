# AI-WORKFLOW-001 — Assistance agentique à la production scientifique
2026-12-06 — Orientation validée; procédures documentées, aucun agent autonome ni outil externe déclaré déployé. Ce document est une déclinaison technique publique, sans archive privée ni stratégie commerciale confidentielle.
## Préséance
PRODUCT-FIRST-001, OPERATING-001, ARCH-002, POSTLAB-FOLLOWUP-001, POSTLAB-GAP-002, ROADMAP, RESULT-001, PROSPECT-001 et UX-001 restent normatifs. V3e / première investigation restent prioritaires; aucune nouvelle couche/moteur/gate ni promotion scientifique. La délégation sert un résultat nécessaire, pas une extension du périmètre.
## Rôles à instancier à la demande
Recherche scientifique, qualification preuves, repérage de données, ingénierie données, économie, économétrie, simulation, prospective, analyse sectorielle, audit prévisions, revue scientifique indépendante, rédaction des résultats. Fonctions transversales : architecture logicielle, code, tests, sécurité, cohérence documentaire, red team. Les rôles ne sont pas des agents permanents; plusieurs peuvent utiliser le même modèle et les mêmes procédures.
## Procédures réutilisables
1. Recherche : publications originales, versions, méthodes, limites, biais, contradictions, réfutation.
2. Source : droits par usage, couverture, unités, granularité, vintages, indépendance et comparabilité.
3. Ingestion : empreintes, versionnement, validation schéma, normalisation et reproductibilité; pas de promotion hors gates.
4. Mécanismes : variables, équations, hypothèses, interactions, identification et limites.
5. Capacités IA : protocole, modèle/date, coût/temps, contrôle, sélection; capacité ≠ adoption ≠ substitution.
6. Scénarios : référence et alternatives, sensibilité, seuils, rétroactions, PROSPECT; pas de probabilité arbitraire.
7. Prévisions : datation ex ante, horizon, métrique, observations et scoring rétrospectif; aucune réécriture.
8. Investigation sectorielle : RESULT-001, triangulation, limites motivées, preuves et sorties conditionnelles.
9. Red team : contre-exemples, tests, indépendance et défauts critiques; aucune auto-certification.
10. Restitution : synthèse/dossier/preuve, droit de sortie, accessibilité et revue; aucune publication automatique.
## Exécution et preuves
Mission = question + périmètre + données autorisées + budget + critères préalables + livrable + revue. Rechercher en parallèle uniquement les sous-tâches indépendantes, intégrer sur branche isolée avec diff, tests et revue. Épingler sources, scripts, versions et résultats, distinguer données réelles/synthétiques. Toute tâche déclenchée par PR, changement de données ou échec de test produit d'abord un diagnostic; aucune écriture destructive, publication, collecte réelle, envoi ou achat implicite. Ne pas transférer archives privées, identités, secrets ou données non autorisées dans ce dépôt public. L'accès aux services IA, API et MCP, ainsi que l'autonomie réelle, sont conditionnés à configuration, droits, coûts, preuves et besoin matériel. Préférer scripts déterministes pour les calculs et qualification humaine pour conclusions scientifiques. Aucun déploiement, nouvelle infrastructure ou service facturé sans justification et autorisation.
## Reçu
Chaque tâche consigne question, commit/versions, preuves, tests réellement exécutés, limites, statut, revue, coût si connu et prochaine action. Aucun DONE sans preuve. Respecter les reçus POSTLAB existants; ce document n'introduit pas de registre parallèle de jalons.

## Compatibilité ARCH-002-ADAPTIVE-20261202
La restriction « aucun nouveau moteur, couche ou gate » concerne ce seul chantier de délégation; elle ne révoque pas l'architecture adaptive. Tout futur composant scientifique reste soumis à BENCH/ADR et à la preuve de valeur matérielle, avec les obligations et gates historiques préservés. Branche de travail : integration/reconciliation-20261129, sans fusion ni publication de produit.


## Matérialisation locale — catalogue public v1
`governance/agent_workflow_catalog_v1.json` contient uniquement 12 rôles scientifiques OL, 10 skills OL et leurs deux dépendances transversales génériques CORE-02/CORE-05. Exécuter avec Python 3.11+ `python scripts/materialize_agent_workflow.py --check` puis, après revue, `python scripts/materialize_agent_workflow.py`. Le script produit 12 SKILL.md, 12 fiches et 12 profils TOML de sous-agents dans la copie locale, sans réseau ni lancement d'agents; le skill de dispatch natif préexistant est conservé. Ne jamais copier le catalogue privé complet. Les agents héritent des permissions du parent: aucune sécurité garantie par instructions seules. Ce chantier ne limite pas la portée de l'architecture adaptive, ne modifie aucun registre ni gate et ne vaut pas preuve scientifique. Compatibilité Codex et exécution de ce sous-ensemble public restent à confirmer.
