"""Regression checks for controller data consumed by the native viewer."""
from pathlib import Path
import json, os, shutil, sys, tempfile, unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from mirum_analysis.nexus_service import Nexus
from mirum_analysis.nexus_engram import describe

class UiContract(unittest.TestCase):
    def test_table_failures_and_extrema(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            ws=Nexus(root/'work')
            p=ws.root/'table.csv'
            for text in ('tick,measure\n1,2,3\n2,3,4\n','tick,tick\n1,2\n'):
                p.write_text(text)
                with self.assertRaises(ValueError):
                    ws.preview(str(p))
            p.write_text('tick,measure\n'+''.join(f'{i},{999 if i==401 else -20 if i==402 else i%3}\n' for i in range(999)))
            view=ws.preview(str(p),width=80)
            self.assertTrue(all(isinstance(v,str) for v in view['fields']))
            self.assertIn([401,999],view['points'])
            self.assertIn([402,-20],view['points'])
            self.assertLessEqual(len(view['points']),160)
            self.assertEqual(view['total'],999)
            self.assertEqual(len(view['rows']),50)
            self.assertEqual(len(ws.dispatch({'action':'init'})['tools']),34)
            ws.close()

    @unittest.skipUnless(os.getenv('NEXUS_TEST_RUN'),'Supply a Nexus recording')
    def test_false_checkpoint_label(self):
        import re
        p=next((Path(os.environ['NEXUS_TEST_RUN'])/'engrams').glob('*_engram_*.h5'))
        with tempfile.TemporaryDirectory() as temp:
            new=Path(temp)/re.sub(r'_t\d{12}_','_t000009999999_',p.name)
            shutil.copyfile(p,new)
            with self.assertRaisesRegex(ValueError,'boundary'):
                describe(new)
            plain=new.rename(new.parent/'single.h5')
            self.assertEqual(describe(plain)['next_tick'],describe(p)['next_tick'])
if __name__=='__main__':unittest.main()
