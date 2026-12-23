"""从已经锁定的报价快照生成对客文件，不重新计算历史价格。"""
import io,json,os,subprocess,tempfile
from server.languages import normalize_language, document_messages
from pathlib import Path
from xml.sax.saxutils import escape

def export_notes(q,text):
    zh=q['language']=='zh'
    notes=[]
    rules=q.get('pricingRules',{}).get('usd') if q['currency']=='USD' else None
    if rules:
        quantities={}
        for line in q['lines']:quantities[line['code']]=quantities.get(line['code'],0)+line['quantity']
        rates=sorted({round((1-(rules['tier3Rate'] if qty>=rules['tier3Qty'] else rules['tier2Rate'] if qty>=rules['tier2Qty'] else 1))*100,4) for qty in quantities.values()})
        applied=' / '.join(f'{rate:g}%' for rate in rates)
        notes.append(f'本单适用优惠：{applied}，按各款数量分别计算；0%表示原价。' if zh else f'Applicable discount: {applied}, calculated separately for each style. 0% means the original price.')
        for tier in [2,3]:
            qty=rules[f'tier{tier}Qty'];off=round((1-rules[f'tier{tier}Rate'])*100,4)
            notes.append(f'每款满 {qty:g} 件，优惠 {off:g}%；同款颜色、尺码合并计算。' if zh else f'{qty:g}+ pieces per style: {off:g}% off. Colors and sizes within each style are combined.')
        savings=round(sum(l['originalPrice']*l['quantity'] for l in q['lines'])-q['total'],2)
        notes.append(f'本单优惠金额：USD {savings:.2f}；各款折后单价及金额见明细。' if zh else f'Discount on this quotation: USD {savings:.2f}. See each line for discounted unit prices and amounts.')
    else:
        notes.append(text['legacyNote'])
    return notes

def export_quote(q,kind,state,language=None,c=None,user=None):
    if c is not None and not (user and user['role']=='admin'):
        from server import catalog_policy
        for line in q.get('lines',[]):
            p=c.execute('SELECT * FROM products WHERE code=?',(line['code'],)).fetchone()
            if p and catalog_policy.private(p['source_category']) and not catalog_policy.can_view(p,user):
                raise PermissionError('报价单包含无权查看的VIP定制款，无法导出')
    # 仅在下载副本中切换语言，不改历史快照或金额。
    q={**q,'language':normalize_language(language if language is not None else q.get('language'))}
    text=document_messages(q['language'])
    q['exportNotes']=export_notes(q,text)
    if kind=='xlsx':
        from server.app import EXPORT_NODE
        from PIL import Image as PILImage, ImageOps
        with tempfile.TemporaryDirectory(dir=state) as tmp:
            p=Path(tmp);images=p/'images';images.mkdir()
            for line in q['lines']:
                with PILImage.open(state/'quote-images'/line['image']) as image:
                    image=ImageOps.exif_transpose(image).convert('RGB')
                    ImageOps.pad(image,(100,100),color='white',method=PILImage.Resampling.LANCZOS).save(images/line['image'],format='PNG')
            (p/'input.json').write_text(json.dumps({'quote':q,'imageRoot':str(images)},ensure_ascii=False))
            env=os.environ.copy()
            result=subprocess.run([str(EXPORT_NODE),str(Path(__file__).with_name('export-xlsx.mjs')),str(p/'input.json'),str(p/'quote.xlsx')],capture_output=True,timeout=120,env=env)
            if result.returncode:raise RuntimeError(result.stderr.decode()[-2000:])
            return (p/'quote.xlsx').read_bytes(),'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    from reportlab.platypus import SimpleDocTemplate,Table,TableStyle,Paragraph,Spacer,Image
    from reportlab.lib import colors
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.pagesizes import A4,landscape
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    font=os.environ.get('PETCIRCLE_PDF_FONT','/System/Library/Fonts/Supplemental/Arial Unicode.ttf')
    if not pdfmetrics.getRegisteredFontNames().__contains__('SiteUnicode'):pdfmetrics.registerFont(TTFont('SiteUnicode',font))
    style=ParagraphStyle('body',fontName='SiteUnicode',fontSize=8,leading=12)
    title=ParagraphStyle('title',fontName='SiteUnicode',fontSize=14,leading=18,textColor=colors.HexColor('#142D42'))
    P=lambda s:Paragraph(escape(str(s)),style)
    language=q['language'];zh=language=='zh';out=io.BytesIO();doc=SimpleDocTemplate(out,pagesize=landscape(A4),leftMargin=20,rightMargin=20,topMargin=18,bottomMargin=28)
    story=[Paragraph('PETCIRCLE | '+text['title'],title),Spacer(1,4),P(q.get('companyZh',q['company']) if zh else q['company']),P(q['number']+' · '+q['createdAt'][:10]+' · '+q['currency']),P(q['buyer']['company']+' | '+q['buyer']['contact']+' | '+q['buyer']['email']),P('levenwong@foxmail.com | WhatsApp +852 8483 1068 | '+text['wechat']+': levenwong'),Spacer(1,6)]
    data=[[P(x) for x in text['pdfHeads']]]
    for l in q['lines']:
        # 100 CSS px = 75 PDF points; contain preserves the source aspect ratio.
        image=Image(str(state/'quote-images'/l['image']),width=75,height=75,kind='proportional')
        box=Table([[image]],colWidths=[75],rowHeights=[75])
        box.setStyle(TableStyle([('LEFTPADDING',(0,0),(-1,-1),0),('RIGHTPADDING',(0,0),(-1,-1),0),('TOPPADDING',(0,0),(-1,-1),0),('BOTTOMPADDING',(0,0),(-1,-1),0),('ALIGN',(0,0),(-1,-1),'CENTER'),('VALIGN',(0,0),(-1,-1),'MIDDLE')]))
        original=l.get('originalPrice')
        size=('均码' if zh else 'One size') if str(l['size']).lower().replace(' ','') in ['均码','onesize'] else l['size']
        data.append([box,P(l['code']),P(l['sku']),P(l['nameZh'] if zh else l['nameEn']),P(l['color'] if zh else l['colorEn']),P(size),P(l['quantity']),P(f"{original:.2f}" if original is not None else text['pending']),P(f"{l['unitPrice']:.2f}"),P(f"{l['amount']:.2f}")])
    data.append([P(text['sum']),'','','','','',P(q['quantity']),'','',P(f"{q['total']:.2f}")])
    table=Table(data,colWidths=[81,65,110,160,55,45,40,70,85,90.89],repeatRows=1,hAlign='LEFT')
    table.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#E8ECEE')),('BACKGROUND',(0,-1),(-1,-1),colors.HexColor('#E8ECEE')),('VALIGN',(0,0),(-1,-1),'MIDDLE'),('LINEBELOW',(0,0),(-1,-1),.4,colors.HexColor('#DDE2E5')),('LEFTPADDING',(0,0),(-1,-1),3),('RIGHTPADDING',(0,0),(-1,-1),3),('TOPPADDING',(0,0),(-1,-1),3),('BOTTOMPADDING',(0,0),(-1,-1),3)]))
    story += [table,Spacer(1,6),*[P(note) for note in q['exportNotes']],P(text['terms'])]
    def footer(canvas,doc):
        canvas.setFont('SiteUnicode',8);canvas.setFillColor(colors.HexColor('#60717C'));canvas.drawString(20,12,q['number']);canvas.drawRightString(822,12,str(doc.page))
    doc.build(story,onFirstPage=footer,onLaterPages=footer)
    return out.getvalue(),'application/pdf'
