import {Workbook, SpreadsheetFile, FileBlob} from '@oai/artifact-tool';
import fs from 'node:fs/promises';
import assert from 'node:assert/strict';

const {rows, headers, choices} = JSON.parse(await fs.readFile('in.json','utf8'));
const wb = Workbook.create({defaultFont:'Helvetica Neue'});
const list = wb.worksheets.add('收藏筛选');
const progress = wb.worksheets.add('筛选进度');
const L = address => list.getRange(address);
const P = address => progress.getRange(address);
const end = rows.length + 1;
const groups = [...new Set(rows.map(r=>r[0]))];
const font = (color='#1A394B',bold=false,size=10) => ({name:'Helvetica Neue',size,color,bold});
const head = (range,fill='#135D5A',color='#FFFFFF') => {
  range.format = {font:font(color,true),fill,horizontalAlignment:'center',verticalAlignment:'center',rowHeight:26};
};
const widths = (sheet, values) => values.forEach((w,i)=>{sheet.getCell(0,i).format.columnWidthPx=w;});
const plain = value => typeof value==='string' && /^[=+\-@]/.test(value) ? '\u200b'+value : value;
const val = (a,v)=>{P(a).values=[[v]];};
const fx = (a,v)=>{P(a).formulas=[[v]];};
const line = (address,value,color='#214954',fill='#E8F2F2') => {
  const r=P(address); r.merge(); r.values=[[value]];
  r.format={fill,font:font(color,true,11),verticalAlignment:'center',rowHeight:28};
};

list.tabColor='#135D5A';
list.showGridLines=false;
widths(list,[129,393,222,88,116,118,158,135,141,505,135]);
const all=L('A1:K'+end);
L('K2:K'+end).setNumberFormat('@');
all.values=[headers,...rows.map(r=>r.map((v,j)=>j===3 ? null : plain(v)))];
const table=list.tables.add('A1:K'+end,true,'WeiboReview');
table.style='TableStyleLight1';table.showFilterButton=true;table.showBandedRows=false;
all.format={font:font(),verticalAlignment:'center',horizontalAlignment:'left',rowHeight:36};
L('D2:D'+end).formulas=rows.map(r=>{
  assert.match(r[3],/^https:\/\/weibo\.com\/[0-9]+\/[a-zA-Z0-9]+$/);
  return ['=HYPERLINK("'+r[3]+'","查看")'];
});
L('F2:F'+end).setNumberFormat('yyyy-mm-dd"  "');
L('K2:K'+end).setNumberFormat('@');
L('F2:F'+end).format.horizontalAlignment='right';
for (const col of ['B','G','H','I','J']) L(col+'2:'+col+end).format.wrapText=true;
for (const col of ['C','D','E']) L(col+'2:'+col+end).format.horizontalAlignment='center';
const length = text => Array.from(String(text)).reduce((n,c)=>n+(c.charCodeAt(0)<128 ? .55 : 1),0);
const height = (text,capacity) => String(text).split('\n').reduce((n,s)=>n+Math.max(1,Math.ceil(length(s)/capacity)),0);
let start=2;
for (let i=0;i<rows.length;i++) {
  const r=rows[i], n=i+2;
  const h=Math.max(height(r[1],26),height(r[6],10),height(r[7],8),height(r[8],9),height(r[9],34));
  if(h>2) L('A'+n+':K'+n).format.rowHeight=Math.min(405, 16*h+6);
  if(i===rows.length-1 || r[0]!==rows[i+1][0]){
    const segment=L('A'+start+':A'+n);
    segment.format.fill=groups.indexOf(r[0])%2 ? '#E9F2FB':'#E3F3ED';
    segment.format.font=font('#225864',true);
    L('A'+n+':K'+n).format.borders={bottom:{style:'thin',color:'#B4CCD1'}};
    start=n+1;
  }
}
L('D2:D'+end).format.font={...font('#12659E'),underline:'single'};
const choice=L('C2:C'+end);
choice.format.fill='#FFF8E9';choice.format.font=font('#795016');
choice.dataValidation={rule:{type:'list',values:choices},ignoreBlanks:true,
  errorAlert:{show:true,style:'stop',title:'请选择处理方式',message:'不确定时请保留“待处理”。'}};
for (const [i,bg,fg] of [[1,'#DDF2E7','#135439'],[2,'#FFE9E2','#922E22'],[3,'#FFE9C5','#844602'],[4,'#E1EEFD','#174D83']])
  choice.conditionalFormats.addCustom('=$C2="'+choices[i]+'"',{fill:bg,font:{bold:true,color:fg}});
head(L('A1:K1'));head(L('C1'),'#FADCA0','#694201');
list.freezePanes.freezeRows(1);
progress.showGridLines=false;
progress.tabColor='#477E90';
widths(progress,[225,84,92,93,107,119,119,101]);
P('A1:H'+(groups.length+14)).format={font:font(),verticalAlignment:'center',rowHeight:23};
line('A1:H1','  微博收藏  /  筛选进度','#FFFFFF','#114F50');
line('A2:H2','  在「收藏筛选」按分类筛选，逐条选择 C 列。空白按待处理统计，填表不会改动微博。');
P('A4:H4').values=[['分类','合计','待处理','只保留','直接取消','归档后取消','归档并保留','选项有误']];
head(P('A4:H4'),'#DCEBF0','#1B4457');
const total=groups.length+5, help=total+3;
const a="'收藏筛选'!$A$2:$A$"+end,c="'收藏筛选'!$C$2:$C$"+end;
line('A'+(help-1)+':H'+(help-1),'  处理方式与执行条件');
const meaning=['先保留，未选择或有冲突的记录也会暂留。','保留在微博，跳过归档。','当批明确要求清理且核对原帖无误后取消收藏。','先写入并验收，确认完整且本批要求清理后再取消收藏。','归档到知识库，继续保留微博收藏。'];
choices.forEach((s,i)=>{
  const n=help+i;
  val('A'+n,s);P('A'+n).format.font=font('#21575E',true);
  P('B'+n+':H'+n).merge();val('B'+n,'  '+meaning[i]);
});
groups.forEach((group,i)=>{
  const j=i+5; val('A'+j,group);
  fx('B'+j,'=COUNTIF('+a+',$A'+j+')');
  for(let k=0;k<5;k++) {
    const q='=COUNTIFS('+a+',$A'+j+','+c+',$A$'+(help+k)+')';
    fx('CDEFG'[k]+j,q+(k===0?'+COUNTIFS('+a+',$A'+j+','+c+',"=")':''));
  }
  fx('H'+j,'=B'+j+'-SUM(C'+j+':G'+j+')');
  if(i%2)P('A'+j+':H'+j).format.fill='#F0F6F7';
});
val('A'+total,'合计');
for(const col of 'BCDEFGH')fx(col+total,'=SUM('+col+'5:'+col+(total-1)+')');
P('A'+total+':H'+total).format={fill:'#D6EEE7',font:font('#194D46',true),rowHeight:27,verticalAlignment:'center'};
P('B5:H'+total).format.horizontalAlignment='center';
wb.recalculate();
const result = await SpreadsheetFile.exportXlsx(wb);
await result.save('review.xlsx');
const check = await SpreadsheetFile.importXlsx(await FileBlob.load('review.xlsx'));
check.recalculate();
const re=check.worksheets.getItem('收藏筛选');
const sum=check.worksheets.getItem('筛选进度');
assert.deepEqual(re.getRange('A1:K1').values[0],headers);
assert.deepEqual(sum.getRange('B'+total+':H'+total).values[0],[rows.length,rows.length,0,0,0,0,0]);
const ids=re.getRange('K2:K'+end).values;
const links=re.getRange('D2:D'+end).formulas;
rows.forEach((r,i)=>{
  assert.equal(ids[i][0],r[10]);
  assert.ok(links[i][0].includes('"'+r[3]+'"'));
});
