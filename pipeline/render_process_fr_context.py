"""Append one private V3e chapter. Existing chapters and scripts are retained."""
import html
from hashlib import sha256
from .vertical_process_fr_context import digest, BLOCK, need

PRIOR_HTML='8999a7df439e2d378e89e447d09d794c6d079f84bbd03183eac39b982e3fd3be'

def esc(s): return html.escape(str(s),quote=True)
def detail(label,body):return '<details><summary>'+esc(label)+'</summary>'+body+'</details>'

PARAMS={
 'accepted_output_definition':'Résultat conforme attendu et méthode de vérification',
 'baseline_human_seconds_per_accepted_output':'Travail humain initial (secondes / résultat accepté)',
 'target_human_seconds_per_accepted_output':'Travail humain résiduel (secondes / résultat accepté)',
 'target_system_seconds_per_attempt':'Temps système (secondes / tentative)',
 'target_first_pass_acceptance':'Taux de conformité au premier passage (résultats / tentatives)',
 'target_rework_seconds':'Temps de reprise (secondes / reprise)',
 'target_escalation_seconds':'Temps de prise en charge (secondes / escalade)',
 'target_volume_and_mix':'Volume par période et composition de la demande',
 'loaded_human_cost_per_hour':'Coût horaire chargé (€/heure)',
 'system_cost_per_attempt':'Coût variable du système (€/tentative)',
 'integration_and_recurring_fixed_cost':'Coût d’intégration (€) et coûts fixes récurrents (€/période)',
 'capacity_and_bottleneck':'Capacité et goulot (résultats acceptés / période)',
 'demand_price_response':'Réponse de la demande aux prix, à qualité comparable',
 'security_and_release_acceptance':'Sécurité, tests et acceptation de la mise en production',
 'software_access_permissions':'Autorisations et environnement logiciel',
 'site_safety_validation':'Validation de la sécurité du site',
 'setup_changeover_and_downtime':'Réglages, changements de série et arrêts (secondes / événement)',
 'capital_utilization_and_maintenance':'Utilisation et maintenance du capital (temps, coûts)'}

def render(original,bundle):
    need(sha256(original.encode()).hexdigest()==PRIOR_HTML,'CONTEXT_HTML_PIN')
    p=bundle['result'];need(bundle['sha256']==digest(p) and p['publication']==BLOCK,'CONTEXT_HTML_DATA')
    cards=[]
    for r in p['processes']:
        need(r['publication']==BLOCK and r['task_equivalence']=='NOT_ESTABLISHED' and r['economic_impact'] is None and r['technology_eligibility'] is None and all(v is None for v in r['economic_inputs'].values()),'CONTEXT_HTML_SCOPE')
        evidence=[]
        for v in r['reviewed_candidates']:
            proofs=''.join('<li>'+esc(q['proof']['member'])+' · ligne '+esc(q['proof']['row'])+' · SHA-256 '+esc(q['proof']['member_sha256'])+'</li>' for q in v['relation_rows'])
            cws=''.join('<li>'+esc(c['onet_esco']['source_relation']+' / '+c['esco_rome_appellation']['source_relation']+' · lignes '+str(c['onet_esco']['proof']['record'])+' / '+str(c['esco_rome_appellation']['proof']['record']) if 'onet_esco' in c else c['source_relation']+' · ligne '+str(c['proof']['record']))+'</li>' for c in v['occupation_crosswalks'])
            evidence.append('<div class="panel" style="min-width:0;overflow-wrap:anywhere"><p class="meta">'+esc(v['source'])+' · '+esc(v['occupation_label'])+'</p><h4>'+esc(v['label'])+'</h4><p><strong>Limite :</strong> '+esc(v['review_gap'])+'</p>'+detail('Relations natives et correspondances', '<ul>'+proofs+cws+'</ul>')+'</div>')
        body='<p>Métier américain : '+esc(r['onet_code'])+' · '+esc(r['native_task']['label'])+'</p><p>'+esc(len(r['rome_documentary_paths']))+' chemins documentaires vers des appellations ROME et leurs fiches actuelles. Ils ne constituent pas une mesure de la fréquence du travail.</p>'
        if evidence:body+=''.join(evidence)
        else:body+='<p class="note">Aucun rapprochement retenu dans la sélection examinée. Les chemins entre professions existent, mais le tri par taille n’a pas été établi par une compétence suffisamment pertinente. Ce n’est pas une preuve d’absence de cette tâche.</p>'
        body+=detail('Mesures manquantes avant calcul économique','<p>Aucune valeur mesurée n’a été fournie dans ce jalon.</p><ul>'+''.join('<li>'+esc(PARAMS[k])+' : non renseigné</li>' for k in r['economic_inputs'])+'</ul>')
        cards.append(detail(r['label']+' · '+('numérique' if r['modality']=='DIGITAL' else 'physique'),body))
    chapter='<section class="chapter" id="contextes-fr-eu"><div class="chapter-head"><div><div class="eyebrow">09 / Contextes professionnels</div><h2>Que retrouve-t-on dans les métiers français et européens ?</h2></div><p>Les référentiels décrivent des compétences. Ils ne prouvent pas qu’un système réalise le travail professionnel au niveau de qualité attendu.</p></div><div class="panel" style="min-width:0;overflow-wrap:anywhere"><h3>Neuf processus examinés, huit avec des rapprochements à vérifier</h3><p>17 liens sélectionnés (8 ESCO, 9 ROME). Les 205 chemins documentaires distincts ne valident aucune équivalence de tâche. Les correspondances de millésimes historiques restent à qualifier.</p>'+''.join(cards)+'<p class="note">Aucune durée, économie, fiabilité industrielle, suppression de poste ou probabilité de remplacement estimée.</p>'+detail('Empreinte de la projection','<p style="overflow-wrap:anywhere">'+esc(bundle['sha256'])+'</p>')+'</div></section>'
    nav='<a href="#preuves">Preuves</a>';anchor='<section class="chapter proof" id="preuves">';need(original.count(nav)==original.count(anchor)==1 and original.count('09 / De la preuve au résultat')==1 and 'id="contextes-fr-eu"' not in original,'CONTEXT_HTML_ANCHOR')
    return original.replace(nav,'<a href="#contextes-fr-eu">Métiers FR / UE</a>'+nav).replace(anchor,chapter+anchor).replace('09 / De la preuve au résultat','10 / De la preuve au résultat')
