"""Run with the bundled Python: python3 scripts/test_ebird.py."""
import tempfile
import unittest
from pathlib import Path
from ebird import month_rate, parse_chart, report
from build import selected
from sources import ordered


def sample(path):
    labels='Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split()
    def line(name, values):
        return name+'\t'+'\t'.join(map(str,values))+'\t\n'
    h=line('',[s for m in labels for s in (m,'','','')])
    h+=line('Sample Size:', [1,9,0,0]+[0]*40+[1,1,1,1])
    h+=line('甲', [1,0,0,0]+[0]*40+[.5]*4)
    h+=line('乙', [.4]*4+[0]*44)
    h+=line('丙', [0]*48)
    h+=line('不确定', [.1]*48)
    path.write_text(h,encoding='utf-8-sig')


class TestEbird(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.path=Path(td.name)/'sample.txt'
        sample(self.path)
        self.taxa=[dict(comName=k,sciName='Genus '+code,speciesCode=code,order='Order',
                        familySciName='Family',category='species' if i<3 else 'slash')
                   for i,(k,code) in enumerate(zip(['甲','乙','丙','不确定'],['aa','bb','cc','dd']))]
        self.st={'seen':[{'name':'其他','sci':'Other species'}],'areas':[]}

    def test_weight_zero_and_missing(self):
        w,rows=parse_chart(self.path)
        self.assertAlmostEqual(month_rate(rows[0],w,1),10)
        self.assertIsNone(month_rate(rows[0],w,2))
        self.assertEqual(month_rate(rows[1],w,12),0)
        with self.assertRaises(ValueError):report(self.path,'样例',[2],self.taxa,self.st)

    def test_months_and_seen(self):
        def get(months):
            return report(self.path,'样例',months,self.taxa,self.st)
        jan=get([1])
        self.assertEqual([b['name'] for b in jan['included']],['乙','甲'])
        winter=get([1,2,12])
        self.assertEqual([b['rate'] for b in winter['included']],[30,20])
        self.assertEqual(len(winter['removed']),2)
        self.st['seen']=[dict(name='旧名',sci='Genus aa')]
        self.assertEqual(get([1,12])['targetCount'],1)
        self.st['seen']=[dict(name='甲',sci='Other species')]
        self.assertEqual(get([1,12])['targetCount'],1)

    def test_reject_shifted_months(self):
        self.path.write_text(self.path.read_text().replace('Jan','Mar'))
        with self.assertRaises(ValueError):parse_chart(self.path)

    def test_legacy_and_new(self):
        a=dict(name='甲',sci='Genus aa',dec=10,jan=None,count=1)
        b=dict(name='乙',sci='Genus bb',dec=0,jan=11,count=2)
        self.assertEqual(ordered([b,a]),[a,b])
        b['rate']=12
        self.assertEqual(list(selected([a,b],[])),[b,a])


if __name__=='__main__':unittest.main()
