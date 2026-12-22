// Launched in a private temporary folder by ebird.py.
import fs from 'node:fs/promises'
import { Workbook, SpreadsheetFile } from '@oai/artifact-tool'
const r=JSON.parse(await fs.readFile('report.json','utf8'))
const wb=Workbook.create(), main=wb.worksheets.add('地区清单')
const compare=r.comparison.length ? wb.worksheets.add('旧课对照') : null
const removed=wb.worksheets.add('未纳入'), raw=wb.worksheets.add('分段频率')
const col=i=>i>26?col(Math.floor((i-1)/26))+col((i-1)%26+1):String.fromCharCode(64+i)
const cell=(s,a,value)=>{s.getRange(a).values=[[value]]}
const span=(s,a,b)=>s.getRange(a+':'+b)
const pct='0.00##"%"'
const ink='#1E3840', teal='#116C60', pale='#E3F2ED', grey='#F2F2F2'
const safe=v=>typeof v==='string' && v.startsWith('=')?"'"+v:v
const monthNames=r.months.map(m=>m+' 月').join('、')
function table(s,title,heads,widths,rows,header=7) {
  const last=col(heads.length+1),end=header+rows.length
  s.showGridLines=false
  const base=span(s,'A2',last+end)
  base.format.font={name:'Helvetica Neue',size:10,color:ink}
  base.format.verticalAlignment='center'
  base.format.rowHeight=14
  s.getRange('A2').format.columnWidth=2.83203125
  widths.forEach((w,i)=>{s.getCell(1,i+1).format.columnWidth=w})
  cell(s,'B2',title)
  const titleRange=span(s,'B2',last+2)
  titleRange.format.rowHeight=23
  titleRange.format.font={name:'Helvetica Neue',size:14,bold:true,color:ink}
  titleRange.format.borders={bottom:{style:'thin',color:'#78A99D'}}
  cell(s,'B3',s.name)
  s.getRange('B3').format.font.color=teal
  cell(s,'A'+header,'x')
  s.getRange('A'+header).format.font.color='#CCD7D4'
  const h=span(s,'B'+header,last+header)
  h.values=[heads]
  h.format.fill=grey
  h.format.font.bold=true
  h.format.horizontalAlignment='center'
  if(rows.length){
    const body=span(s,'B'+(header+1),last+end)
    body.values=rows.map(row=>row.map(safe))
    body.format.horizontalAlignment='left'
  }
  s.freezePanes.freezeRows(header)
  return end
}
function note(s,n,text) {
  cell(s,'B'+n,text)
  s.getRange('B'+n).format.font.italic=true
}
const n=r.months.length, endM=col(4+n)
const end=table(main,r.area+'观鸟预习（'+monthNames+'）',
  ['中文名','预习顺序','预习频率%',...r.months.map(m=>'eBird'+m+'月频率%'),'学名','目','科','筛选依据','eBird 原名','eBird 学名','物种代码'],
  [26,15,18,...r.months.map(()=>21),35,26,26,32,33,36,17],
  r.included.map(b=>[b.name,b.rank||'已见',null,...r.months.map(()=>null),b.sci,b.order,b.family,b.why,b.raw,b.latin,b.code]))
main.tabColor=teal
note(main,5,'共 '+r.targetCount+' 种待预习，按所选月份的平均频率降序排列。已见 '+(r.included.length-r.targetCount)+' 种列在后面，供羽习更新时重新筛选。')
note(main,6,'各月按分段清单数加权，月份等权。无样本的月份不参与平均。导入用名沿用本地同种记录，右侧保留 eBird 原名。')
if(r.targetCount){
  const priorities=span(main,'C8','C'+(7+r.targetCount))
  priorities.format.fill=pale
  priorities.format.font.bold=true
  priorities.format.font.color=teal
  const score=span(main,'D8','D'+(7+r.targetCount))
  score.format.font.bold=true
  score.format.font.color=teal
}
span(main,'C8',endM+end).format.horizontalAlignment='right'
span(main,'D8',endM+end).setNumberFormat(pct)
span(main,'B8','B'+end).format.font.bold=true
if(r.targetCount<r.included.length)span(main,'C'+(8+r.targetCount),'C'+end).format.font.color='#6D797A'
const removedRows=r.removed.slice().sort((a,b)=>Number(b[1].includes('核对'))-Number(a[1].includes('核对')))
table(removed,'未纳入预习的条目',['原表名称','原因','学名或说明','分段频率行号'],[47,28,64,20],
      removedRows.map(([nm,why,ex,i])=>[nm,why,ex,i+10]))
note(removed,5,'原表共 '+r.raw.length+' 行，其中 '+r.valid+' 行匹配种级名录。下列条目保留供核对，不进入羽习。')
note(removed,6,'所选月份没有正频率时，仅说明这些时段的原表未显示检出，其他月份仍可能有记录。')
if(removedRows.length)span(removed,'E8','E'+(7+removedRows.length)).format.horizontalAlignment='right'
if(removedRows[0]?.[1].includes('核对'))span(removed,'B8','D8').format.fill='#FFF0D9'
if(compare){
  const c=r.comparison.slice().sort((a,b)=>a[5]===b[5]?0:['本次新增','仅旧课收录','仍在预习表'].indexOf(a[5])-['本次新增','仅旧课收录','仍在预习表'].indexOf(b[5]))
  const last=table(compare,r.area+'预习名单变化',['中文名','学名','旧表1月频率%','旧表12月频率%','旧表记录次数','对照结果','新顺序'],[26,35,21,21,20,22,14],c)
  note(compare,5,'旧课按当前已见名单重筛。旧表中有记录次数但没有正频率的鸟种，可能不会出现在本次名单中。')
  note(compare,6,'空白表示旧表缺失或未收录。记录次数仅供对照，不参与本次排序。')
  span(compare,'D8','E'+last).setNumberFormat(pct)
  span(compare,'D8','F'+last).format.horizontalAlignment='right'
  span(compare,'H8','H'+last).format.horizontalAlignment='right'
  span(compare,'F8','F'+last).setNumberFormat('#,##0')
  span(compare,'G8','G'+last).conditionalFormats.addCustom('=G8="本次新增"',{fill:pale})
}
const rawEnd=table(raw,'eBird 全年观测频率',['分类单元',...Array.from({length:48},(_,i)=>(1+Math.floor(i/4))+'月第'+(1+i%4)+'段')],
  [47,...Array(48).fill(16)],[['清单数',...r.weights],...r.raw],8)
note(raw,5,r.filename)
note(raw,6,'每月前 3 段各 7 天，第 4 段至月末。单元格显示百分比，底层数值与原表一致。')
cell(raw,'B7','eBird 下载入口')
cell(raw,'C7','物种名录')
cell(raw,'D7','频率定义')
cell(raw,'E7','分类拆分')
span(raw,'B7','E7').format.font={name:'Helvetica Neue',size:10,color:teal,underline:'single'}
span(raw,'C9','AX'+rawEnd).format.horizontalAlignment='right'
span(raw,'C9','AX9').setNumberFormat('#,##0')
span(raw,'B9','AX9').format.fill=pale
span(raw,'B9','AX9').format.font.bold=true
span(raw,'C10','AX'+rawEnd).setNumberFormat('0.0000%')
const calculations=r.included.map((b,k)=>{
  const i=b.idx+10
  const freq=r.months.map(m=>{
    const left=col(3+4*(m-1)),right=col(6+4*(m-1))
    const weights="'分段频率'!"+left+'$9:'+right+'$9'
    const data="'分段频率'!"+left+i+':'+right+i
    return '=IFERROR(SUMPRODUCT('+weights+','+data+')*100/SUM('+weights+'),"n.a.")'
  })
  return ['=IFERROR(AVERAGE(E'+(8+k)+':'+endM+(8+k)+'),"n.a.")',...freq]
})
span(main,'D8',endM+end).formulas=calculations
wb.recalculate()
const inspect=await wb.inspect({kind:'table',range:'地区清单!B7:G9',include:'values,formulas',tableMaxRows:3,tableMaxCols:6,maxChars:650})
if(process.env.EBIRD_PREVIEW)console.log(inspect.ndjson)
const errors=await wb.inspect({kind:'match',searchTerm:'#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A|#NUM!|#NULL!|#SPILL!|#CALC!',options:{useRegex:true,maxResults:8}})
if(/#REF!|#DIV\/0!|#VALUE!|#NUM!|#NAME\?|#N\/A/.test(errors.ndjson))throw Error(errors.ndjson)
if(process.env.EBIRD_PREVIEW){
  for(const sheet of [main,compare,removed,raw].filter(Boolean)){
    const blob=await wb.render({sheetName:sheet.name,range:sheet===removed?'A1:E14':sheet===raw?'A1:H15':sheet===compare?'A1:H15':'A1:I17',scale:1.1,format:'png'})
    await fs.writeFile(process.env.EBIRD_PREVIEW+'/'+sheet.name+'.png',new Uint8Array(await blob.arrayBuffer()))
  }
}
await (await SpreadsheetFile.exportXlsx(wb)).save('report.xlsx')
