import fs from 'node:fs/promises';
import { Workbook, SpreadsheetFile } from '@oai/artifact-tool';

const [input,output]=process.argv.slice(2);
const {quote:q,imageRoot}=JSON.parse(await fs.readFile(input,'utf8'));
const config=JSON.parse(await fs.readFile(new URL('../shared/languages.json',import.meta.url),'utf8'));
const language=config.languages.find(l=>l.code===q.language&&l.enabled)?.code||config.default;
const messages=JSON.parse(await fs.readFile(new URL('../shared/document-messages.json',import.meta.url),'utf8'));
const text={...messages[config.fallback],...Object.fromEntries(Object.entries(messages[language]||{}).filter(([,v])=>v))};
const zh=language==='zh', wb=Workbook.create(),sheet=wb.worksheets.add(text.sheet);
const literal=v=>typeof v==='string'&&/^[=+@-]/.test(v)?"'"+v:v;
const title=`PETCIRCLE | ${text.title} · ${q.number} · ${q.currency} · ${q.createdAt.slice(0,10)}`;
for(let row=1;row<=4;row++)sheet.getRange(`A${row}:J${row}`).merge();
sheet.getRange('A1').values=[[title]];
sheet.getRange('A2').values=[[zh?(q.companyZh||q.company):q.company]];
sheet.getRange('A3').values=[[literal(`${q.buyer.company} | ${q.buyer.contact} | ${q.buyer.email} | ${q.buyer.country}`)]];
sheet.getRange('A4').values=[[`levenwong@foxmail.com | WhatsApp +852 8483 1068 | ${text.wechat}: levenwong | +86 130 0324 6055`]];
const headings=text.xlsxHeads;
sheet.getRange('A5:J5').values=[headings];
sheet.getRange('A1:J3').format.font={name:'Arial',size:11};
sheet.getRange('A1:J4').format.rowHeight=25;
sheet.getRange('A1:J4').format.wrapText=true;
sheet.getRange('A1:J1').format.fill='#142D42';sheet.getRange('A1:J1').format.font={bold:true,color:'#FFFFFF',size:14};
sheet.getRange('A5:J5').format.verticalAlignment='center';sheet.getRange('A5:J5').format.wrapText=true;sheet.getRange('A5:J5').format.rowHeight=42;
sheet.getRange('A5:J5').format.fill='#E8ECEE';sheet.getRange('A5:J5').format.font={bold:true};
sheet.getRange(`A6:J${q.lines.length+12}`).format.font={name:'Arial',size:10};
const widths=[112,110,150,240,105,70,86,108,128,120];
for(let i=0;i<widths.length;i++)sheet.getRange(`${String.fromCharCode(65+i)}:${String.fromCharCode(65+i)}`).format.columnWidthPx=widths[i];
for(let i=0;i<q.lines.length;i++){
  const l=q.lines[i],r=i+6;
  const values=['',l.code,l.sku,zh?l.nameZh:l.nameEn,zh?l.color:l.colorEn,(/^(均码|one\s*size)$/i.test(l.size)?(zh?'均码':'One size'):l.size),l.quantity,l.originalPrice??text.pending,l.unitPrice,l.amount];
  sheet.getRange(`A${r}:J${r}`).values=[values.map(literal)];
  // Fixed minimum row height; expand only if long names/codes need more space.
  const textHeight=Math.max(...values.map((value,j)=>Math.ceil(String(value).split('').reduce((n,c)=>n+(/[^\x00-\x7f]/.test(c)?14:8),0)/(widths[j]-12))*16+12));
  sheet.getRange(`A${r}:J${r}`).format.rowHeightPx=Math.max(110,textHeight);
  sheet.getRange(`A${r}:J${r}`).format.wrapText=true;
  sheet.getRange(`A${r}:J${r}`).format.verticalAlignment='center';
  sheet.getRange(`J${r}`).formulas=[[`=ROUND(G${r}*I${r},2)`]];
  const contained=await fs.readFile(imageRoot+'/'+l.image);
  sheet.images.add({dataUrl:'data:image/png;base64,'+Buffer.from(contained).toString('base64'),anchor:{from:{row:r-1,col:0},extent:{widthPx:100,heightPx:100}}});
}
const last=q.lines.length+6;
sheet.getRange(`F${last}:J${last}`).values=[[text.sum,q.quantity,'','',q.total]];
sheet.getRange(`G${last}`).formulas=[[`=SUM(G6:G${last-1})`]];
sheet.getRange(`J${last}`).formulas=[[`=ROUND(SUM(J6:J${last-1}),2)`]];
sheet.getRange(`H6:J${last}`).setNumberFormat('0.00');
sheet.getRange(`A${last}:J${last}`).format.rowHeightPx=28;
sheet.getRange(`A${last}:J${last}`).format.fill='#E8ECEE';
sheet.getRange(`A5:J${last}`).format.borders={insideHorizontal:{style:'thin',color:'#DCE1E3'}};
for(const [i,note] of [...q.exportNotes,text.xlsxTerms].entries()){
  const r=last+2+i;
  sheet.getRange(`A${r}:J${r}`).merge();sheet.getRange(`A${r}`).values=[[literal(note)]];
  sheet.getRange(`A${r}:J${r}`).format.wrapText=true;sheet.getRange(`A${r}:J${r}`).format.rowHeightPx=30;
}
wb.recalculate();
const file=await SpreadsheetFile.exportXlsx(wb);await file.save(output);
if(process.env.PETCIRCLE_EXPORT_PREVIEW){const p=await wb.render({sheetName:sheet.name,range:`A1:J${last+q.exportNotes.length+2}`,scale:1,format:'png'});await fs.writeFile(process.env.PETCIRCLE_EXPORT_PREVIEW,new Uint8Array(await p.arrayBuffer()));}
