import csv,io,zipfile,unittest
from pipeline.native_source_adapter import esco_nodes,esco_edges,rome_data,delta_data,read_member
from pipeline.native_projection import NativeProjection

def arc(tables):
    b=io.BytesIO()
    with zipfile.ZipFile(b,'w') as z:
        for name,rows in tables.items():
            s=io.StringIO();w=csv.writer(s);w.writerows(rows);z.writestr(name,s.getvalue())
    return zipfile.ZipFile(io.BytesIO(b.getvalue()))
class TestAdapter(unittest.TestCase):
    def test_rome_paths_and_provenance(self):
        prefix=lambda n:f'unix_{n}_v462_utf8.csv'
        z=arc({prefix('referentiel_code_rome'):[['code_rome'],['A0001'],['A0002']],prefix('referentiel_competence'):[['code_ogr','code_macro_comp'],['m','1'],['c','']],prefix('rubrique_mobilite'):[['code_rome','code_rome_cible','numero_ordre'],['A0001','A0002','1']],prefix('arborescence_competences'):[['code_domaine_competence','code_enjeu','code_objectif','code_ogr_macro_competence','code_ogr_competence'],['d','e','o','m','c'],['d','e','o','m','']]})
        nodes,edges=rome_data(z);g=NativeProjection(nodes,edges);self.assertEqual(g.audit()['source_edges'],5);self.assertEqual(sum(len(x.proofs) for x in edges),8)
    def test_esco_native_relation(self):
        z=arc({'occupations_fr.csv':[['conceptUri'],['o']],'ISCOGroups_fr.csv':[['conceptUri'],['i']],'skills_fr.csv':[['conceptUri','skillType'],['s','skill/competence'],['k','knowledge']],'skillGroups_fr.csv':[['conceptUri'],['g']],'broaderRelationsOccPillar_fr.csv':[['conceptUri','broaderUri','broaderType'],['o','i','ISCOGroup']],'broaderRelationsSkillPillar_fr.csv':[['conceptUri','broaderUri','broaderType'],['s','g','SkillGroup']],'skillSkillRelations_fr.csv':[['originalSkillUri','relatedSkillUri','relationType'],['s','k','essential']]})
        ns=esco_nodes(z,'fr');es=esco_edges(z,'fr',ns);self.assertEqual(len(es),3);self.assertEqual(ns['k'].kind,'knowledge')
    def test_delta_preserves_source_fields_no_base(self):
        z=arc({'/delta.csv':[['concept URI','concept prefLabel','field','old value','new value','action','language'],['x','label','altLabel','','v','Added','None']]});r=list(delta_data(z))[0];self.assertIsNone(r.from_version);self.assertEqual(r.old,'');self.assertEqual(r.language,'None');self.assertEqual(r.new,'v')
    def test_wrong_schema_rejected(self):
        z=arc({'x.csv':[['wrong'],['a']]});self.assertRaisesRegex(ValueError,'SOURCE_SCHEMA',lambda:list(read_member(z,'x.csv','fr',{'required'})))
if __name__=='__main__':unittest.main()
