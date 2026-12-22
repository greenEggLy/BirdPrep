"""Preserve formula caches while adding filtering, two-axis panes and source links."""
from zipfile import ZipFile, ZIP_DEFLATED
from xml.etree import ElementTree as ET
from openpyxl.utils import get_column_letter

SS = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
DOC = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
REL = 'http://schemas.openxmlformats.org/package/2006/relationships'
ET.register_namespace('x',SS)
ET.register_namespace('r',DOC)

def x(tag):return '{'+SS+'}'+tag

def encode(root):return ET.tostring(root,encoding='utf-8',xml_declaration=True)

def finish(book,r):
    # Only sheets authored by ebird_workbook.mjs. Do not apply to existing files.
    config=[(7,len(r['included']),11+len(r['months']))]
    if r['comparison']:config.append((7,len(r['comparison']),8))
    config.extend([(7,len(r['removed']),5),(9,len(r['raw']),50)])
    out=book.with_suffix('.tmp')
    with ZipFile(book) as source, ZipFile(out,'w',ZIP_DEFLATED) as target:
        for name in source.namelist():
            if name=='xl/workbook.xml':
                root=ET.fromstring(source.read(name))
                calc=root.find(x('calcPr'))
                if calc is None:calc=ET.SubElement(root,x('calcPr'))
                calc.attrib.update(calcMode='autoNoTable',iterate='1',iterateCount='100',iterateDelta='0.001')
                target.writestr(name,encode(root))
            elif not name.startswith('xl/worksheets/sheet') or not name.endswith('.xml'):
                target.writestr(name,source.read(name))
        for i,(header,n,cols) in enumerate(config,1):
            sheet='xl/worksheets/sheet%d.xml'%i
            root=ET.fromstring(source.read(sheet))
            last=get_column_letter(cols)+str(header+n)
            root.insert(list(root).index(root.find(x('sheetViews'))),ET.Element(x('dimension'),ref='A1:'+last))
            pane=root.find('.//'+x('pane'))
            pane.attrib.update(xSplit='2',ySplit=str(header),topLeftCell='C'+str(header+1),activePane='bottomRight')
            idx=list(root).index(root.find(x('sheetData')))+1
            if i<len(config) and n:
                root.insert(idx,ET.Element(x('autoFilter'),ref='B'+str(header)+':'+last))
            if i==len(config):
                refs=ET.Element('{'+REL+'}Relationships')
                urls=['https://ebird.org/GuideMe?cmd=changeLocation',r['taxonomy'],
                      'https://support.ebird.org/en/support/solutions/articles/48001255130-ebird-bar-charts-and-graphs',
                      'https://www.birds.cornell.edu/clementschecklist/updates-and-corrections-october-2026/']
                links=ET.Element(x('hyperlinks'))
                root.insert(idx,links)
                for col,url in zip('BCDE',urls):
                    key='rId'+col
                    ET.SubElement(links,x('hyperlink'),{'ref':col+'7','{'+DOC+'}id':key})
                    ET.SubElement(refs,'{'+REL+'}Relationship',Id=key,Type=DOC+'/hyperlink',Target=url,TargetMode='External')
                target.writestr('xl/worksheets/_rels/sheet%d.xml.rels'%i,encode(refs))
            target.writestr(sheet,encode(root))
    out.replace(book)
