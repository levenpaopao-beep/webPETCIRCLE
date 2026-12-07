"""对客导出合同：隔离样本、不读取或改写客户订单。"""
import copy
import io
from pathlib import Path
import tempfile
import unittest
import zipfile
import xml.etree.ElementTree as ET

from PIL import Image
from pypdf import PdfReader
import openpyxl
from server.exports import export_quote


class ExportTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.state=Path(self.tmp.name)
        (self.state/'quote-images').mkdir()
        Image.new('RGB',(240,480),'#BC7651').save(self.state/'quote-images/sample.jpg')
        self.quote={'number':'PC-EXPORT-SAMPLE','createdAt':'2026-10-16T08:00:00Z','language':'zh','currency':'USD','company':'PETCIRCLE','companyZh':'PETCIRCLE','buyer':{'company':'Sample Shop','contact':'Buyer','email':'buyer@example.com','country':'UK'},'quantity':500,'total':950,'pricingRules':{'usd':{'tier2Qty':300,'tier3Qty':500,'tier2Rate':.97,'tier3Rate':.95}},'lines':[{'code':'PC001','sku':'PC001-RED-ONESIZE','nameEn':'Soft Cotton Pet Shirt','nameZh':'宠物纯棉衣服','color':'红色','colorEn':'Red','size':'均码','quantity':500,'originalPrice':2,'unitPrice':1.9,'amount':950,'image':'sample.jpg','unitWeightG':120,'cartonQty':50,'cartonSize':'40x30x30 cm'}]}

    def tearDown(self):
        self.tmp.cleanup()

    def test_bilingual_layout_images_totals_and_snapshot(self):
        before=copy.deepcopy(self.quote)
        for lang in ['en','zh']:
            for kind in ['pdf','xlsx']:
                with self.subTest(language=lang,kind=kind):
                    data,_=export_quote(self.quote,kind,self.state,lang)
                    if kind=='pdf':
                        reader=PdfReader(io.BytesIO(data))
                        self.assertEqual(len(reader.pages),1)
                        text=' '.join(reader.pages[0].extract_text().split())
                        self.assertIn('Merchant Code' if lang=='en' else '商家编码',text)
                        self.assertIn('PC001-RED-ONESIZE',text)
                        self.assertIn('One size' if lang=='en' else '均码',text)
                        self.assertIn('950.00',text)
                        self.assertIn('5%',text)
                        self.assertNotIn('40x30x30',text)
                        self.assertLessEqual(float(reader.pages[0].mediabox.width),842)
                    else:
                        workbook=openpyxl.load_workbook(io.BytesIO(data),data_only=True)
                        sheet=workbook.active
                        self.assertEqual(sheet.max_column,10)
                        self.assertEqual(sheet['C6'].value,'PC001-RED-ONESIZE')
                        self.assertEqual(sheet['G7'].value,500)
                        self.assertEqual(sheet['H6'].value,2)
                        self.assertEqual(sheet['I6'].value,1.9)
                        self.assertEqual(sheet['J7'].value,950)
                        self.assertEqual(sheet.row_dimensions[6].height,82.5)
                        cells=' '.join(str(c.value) for row in sheet for c in row if c.value is not None)
                        self.assertNotIn('40x30x30',cells)
                        with zipfile.ZipFile(io.BytesIO(data)) as archive:
                            drawing=ET.fromstring(archive.read('xl/drawings/drawing1.xml'))
                            ns={'x':'http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing'}
                            extent=drawing.find('.//x:ext',ns)
                            self.assertEqual((extent.get('cx'),extent.get('cy')),('952500','952500'))
                            media=next(n for n in archive.namelist() if n.startswith('xl/media/'))
                            image=Image.open(io.BytesIO(archive.read(media)))
                            self.assertEqual(image.size,(100,100))
                            self.assertEqual(image.getpixel((0,50))[:3],(255,255,255))
        self.assertEqual(self.quote,before)

    def test_long_names_and_repeated_pdf_headers(self):
        q=copy.deepcopy(self.quote)
        q['lines']=[{**q['lines'][0],'sku':f'PC001-{i:03d}','nameEn':'Soft Cotton Pet Shirt with Adjustable Fastening and Full Coverage for Comfortable Daily Wear'} for i in range(12)]
        q['quantity']=6000;q['total']=11400
        data,_=export_quote(q,'pdf',self.state,'en')
        reader=PdfReader(io.BytesIO(data))
        self.assertGreater(len(reader.pages),1)
        text=' '.join(p.extract_text() for p in reader.pages)
        for i in range(12):self.assertEqual(text.count(f'PC001-{i:03d}'),1)
        for p in reader.pages:
            if 'PC001-' in p.extract_text():self.assertIn('Merchant Code',p.extract_text())

    def test_legacy_prices_not_reconstructed_from_current_settings(self):
        q=copy.deepcopy(self.quote);q.pop('pricingRules');q['lines'][0].pop('originalPrice')
        for kind in ['pdf','xlsx']:
            data,_=export_quote(q,kind,self.state,'en')
            if kind=='xlsx':
                sheet=openpyxl.load_workbook(io.BytesIO(data),data_only=True).active
                self.assertEqual(sheet['H6'].value,'Subject to confirmation')
                self.assertEqual(sheet['I6'].value,1.9)
                self.assertEqual(sheet['J7'].value,950)
            else:self.assertIn('950.00',PdfReader(io.BytesIO(data)).pages[0].extract_text())


if __name__=='__main__':unittest.main()
