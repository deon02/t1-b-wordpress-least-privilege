"""Create editable IEEE style manuscript and a matching printable research paper."""
import copy, json, math, textwrap
from pathlib import Path
from xml.sax.saxutils import escape
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import Paragraph, Table, TableStyle, Image, Spacer, Flowable
from reportlab.lib import colors
from docx import Document
from docx.shared import Inches, Pt
from docx.shared import RGBColor
from docx.enum.section import WD_SECTION_START
from docx.enum.text import WD_BREAK, WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
ROOT=Path(__file__).resolve().parent

class Group(Flowable):
    def __init__(self,items):Flowable.__init__(self);self.items=items
    def wrap(self,width,height):
        self.width=width;self.measure=[(x,x.wrap(width,10000)[1]) for x in self.items]
        self.height=sum(h+x.getSpaceAfter() for x,h in self.measure);return width,self.height
    def split(self,width,height):return []
    def draw(self):
        y=self.height
        for x,h in self.measure:y-=h;x.drawOn(self.canv,0,y);y-=x.getSpaceAfter()

def plots():
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    p=json.loads((ROOT.parent.parent/'experiment/results/privilege-analysis.json').read_text())
    s=json.loads((ROOT.parent.parent/'experiment/results/performance-analysis.json').read_text())
    plt.rcParams.update({'font.family':'serif','font.size':9,'axes.spines.top':False,'axes.spines.right':False})
    fig,ax=plt.subplots(figsize=(3.5,2.05),layout='constrained')
    x=[0,1];g=[p[k]['granted_units'] for k in ['baseline','runtime']];e=[p[k]['exercised_units'] for k in ['baseline','runtime']]
    ax.bar([v-.16 for v in x],g,.32,label='Granted',color='#777777')
    ax.bar([v+.16 for v in x],e,.32,label='Exercised',color='#164e63')
    ax.set_xticks(x,['Baseline','Runtime']);ax.set_ylabel('Object privilege units');ax.set_xlabel('Database account configuration');ax.legend(frameon=False,fontsize=8)
    for i,(gg,ee) in enumerate(zip(g,e)):
        ax.text(i-.16,gg+2,str(gg),ha='center',fontsize=8);ax.text(i+.16,ee+2,str(ee),ha='center',fontsize=8)
    ax.set_ylim(0,190);fig.savefig(ROOT/'privilege-gap.png',dpi=240);plt.close(fig)
    fig,axes=plt.subplots(2,1,figsize=(3.5,2.8),layout='constrained',sharex=True)
    for ax,metric,label in zip(axes,['median_ms','p95_ms'],['Median latency (ms)','95th percentile (ms)']):
        for cfg,style,col in [('baseline','o-','#777777'),('runtime','s--','#164e63')]:
            rows=[r for r in s['rows'] if r['configuration']==cfg]
            ax.plot([r['repetition'] for r in rows],[r[metric] for r in rows],style,color=col,label=cfg.title(),markersize=3)
        ax.set_ylabel(label,fontsize=8);ax.set_xticks(range(1,6));ax.grid(axis='y',alpha=.15)
    axes[0].legend(frameon=False,ncol=2,fontsize=8);axes[-1].set_xlabel('Paired repetition')
    fig.savefig(ROOT/'performance.png',dpi=240);plt.close(fig)

def flows(items,colwidth):
    normal=ParagraphStyle('Body',fontName='Times-Roman',fontSize=10,leading=11.4,spaceAfter=5,alignment=4)
    head=ParagraphStyle('Head',parent=normal,fontName='Times-Bold',fontSize=10,leading=12,spaceBefore=7,spaceAfter=5,alignment=1)
    small=ParagraphStyle('Small',parent=normal,fontSize=8,leading=9,spaceAfter=3,alignment=0,splitLongWords=True)
    caption=ParagraphStyle('Caption',parent=small,fontSize=8,leading=9.5,spaceAfter=7)
    out=[]
    for b in items:
        kind=b['kind']
        if kind in ['paragraph','heading','reference']:
            text=escape(b['text']).replace(' — ',' - ')
            out.append(Paragraph(text,head if kind=='heading' else small if kind=='reference' else normal))
        elif kind=='table':
            group=[Paragraph(escape(b['title']),caption)]
            n=len(b['headers']);weights=[.43]+[(.57/(n-1))]*(n-1)
            rows=[[Paragraph(escape(str(t)),small) for t in row] for row in [b['headers'],*b['rows']]]
            t=Table(rows,colWidths=[colwidth*w for w in weights],hAlign='LEFT')
            t.setStyle(TableStyle([('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),2),('RIGHTPADDING',(0,0),(-1,-1),2),('TOPPADDING',(0,0),(-1,-1),3),('BOTTOMPADDING',(0,0),(-1,-1),3),('LINEABOVE',(0,0),(-1,0),.5,colors.black),('LINEBELOW',(0,0),(-1,0),.35,colors.black),('LINEBELOW',(0,-1),(-1,-1),.5,colors.black)]))
            out.append(Group(group+[t,Spacer(1,7)]))
        elif kind=='figure':
            from PIL import Image as PILImage
            im=PILImage.open(ROOT/b['file']);w,h=im.size
            out.append(Group([Image(str(ROOT/b['file']),width=colwidth,height=colwidth*h/w),Paragraph(escape(b['caption']),caption)]))
    return out

def place(c,items,width,x,y,bottom):
    """Draw flowables, allowing paragraphs to split at a column boundary."""
    remaining=list(items)
    while remaining:
        obj=remaining.pop(0);w,h=obj.wrap(width,y-bottom)
        if h<=y-bottom+.01:
            obj.drawOn(c,x,y-h);y-=h+obj.getSpaceAfter()
        else:
            pieces=obj.split(width,y-bottom)
            if pieces:
                first=pieces.pop(0);_,hh=first.wrap(width,y-bottom)
                first.drawOn(c,x,y-hh);y-=hh
                remaining=pieces+remaining
            else:remaining.insert(0,obj)
            break
    return remaining,y

def build_pdf(data):
    path=ROOT.parent/'T1-B_Final_Paper_Deon_Hyskollari.pdf'
    c=canvas.Canvas(str(path),pagesize=A4);c.setTitle(data['title']);c.setAuthor(data['author'])
    W,H=A4;left=46;gap=18;cw=(W-2*left-gap)/2;bottom=45;number=0;layout=[]
    for pi,blocks in enumerate([[b for page in data['pages'] for b in page]]):
        todo=flows(blocks,cw)
        while todo:
            number+=1;top=H-47
            if number==1:
                title=textwrap.wrap(data['title'],width=42)
                c.setFont('Times-Roman',22)
                for j,line in enumerate(title):c.drawCentredString(W/2,H-62-j*26,line)
                c.setFont('Times-Roman',11);c.drawCentredString(W/2,H-112,data['author'])
                c.setFont('Times-Roman',10);c.drawCentredString(W/2,H-128,'Software and Database Security   Lecturer '+data['lecturer'])
                c.drawCentredString(W/2,H-142,data['date']);top=H-161
            todo,yl=place(c,todo,cw,left,top,bottom)
            todo,yr=place(c,todo,cw,left+cw+gap,top,bottom)
            c.setFont('Times-Roman',8);c.drawCentredString(W/2,25,str(number));c.showPage()
            layout.append({'page':number,'source_section':pi+1,'left_bottom':yl,'right_bottom':yr,'overflow':bool(todo)})
    c.save();(ROOT/'pdf-layout.json').write_text(json.dumps(layout,indent=2))
    print('PDF pages',number)

def setcols(section,n):
    cols=section._sectPr.find(qn('w:cols'))
    if cols is None:cols=OxmlElement('w:cols');section._sectPr.append(cols)
    cols.set(qn('w:num'),str(n));cols.set(qn('w:space'),'360')

def build_docx(data):
    d=Document();sec=d.sections[0]
    sec.page_width=Inches(8.2677);sec.page_height=Inches(11.6929)
    sec.top_margin=Inches(.65);sec.bottom_margin=Inches(.65);sec.left_margin=Inches(.64);sec.right_margin=Inches(.64)
    for name in ['Normal','Title','Heading 1','Caption']:
        st=d.styles[name];st.font.name='Times New Roman';st.font.color.rgb=RGBColor(0,0,0)
        for el in st.element.xpath('.//w:pBdr'):
            el.getparent().remove(el)
        for el in st.element.xpath('.//w:rFonts'):
            for attr in ['asciiTheme','hAnsiTheme','eastAsiaTheme','cstheme']:
                el.attrib.pop(qn('w:'+attr),None)
    st=d.styles['Normal'];st.font.size=Pt(10);st.paragraph_format.line_spacing=1;st.paragraph_format.space_after=Pt(5)
    st.paragraph_format.alignment=WD_ALIGN_PARAGRAPH.JUSTIFY
    d.styles['Heading 1'].font.size=Pt(10);d.styles['Heading 1'].paragraph_format.space_before=Pt(7);d.styles['Heading 1'].paragraph_format.space_after=Pt(5)
    d.styles['Heading 1'].paragraph_format.alignment=WD_ALIGN_PARAGRAPH.CENTER
    p=d.add_paragraph(data['title'],'Title');p.alignment=WD_ALIGN_PARAGRAPH.CENTER
    for r in p.runs:r.font.size=Pt(24);r.font.bold=False;r.font.name='Times New Roman';r.font.color.rgb=RGBColor(0,0,0)
    for txt in [data['author'],'Software and Database Security','Lecturer '+data['lecturer'],data['date']]:
        p=d.add_paragraph(txt);p.alignment=WD_ALIGN_PARAGRAPH.CENTER;p.paragraph_format.space_after=Pt(3)
    sec=d.add_section(WD_SECTION_START.CONTINUOUS);setcols(sec,2)
    for pi,blocks in enumerate(data['pages']):
        for b in blocks:
            kind=b['kind']
            if kind in ['paragraph','heading','reference']:
                p=d.add_paragraph(b['text'],'Heading 1' if kind=='heading' else 'Normal')
                if kind=='reference':
                    for r in p.runs:r.font.size=Pt(8)
                    p.paragraph_format.space_after=Pt(3);p.paragraph_format.alignment=WD_ALIGN_PARAGRAPH.LEFT
            elif kind=='figure':
                d.add_picture(str(ROOT/b['file']),width=Inches(3.35));p=d.add_paragraph(b['caption'],'Caption')
                for r in p.runs:r.font.size=Pt(8)
            elif kind=='table':
                p=d.add_paragraph(b['title'],'Caption')
                p.paragraph_format.keep_with_next=True
                for r in p.runs:r.font.size=Pt(8)
                t=d.add_table(rows=1,cols=len(b['headers']));t.autofit=False
                vals=[b['headers'],*b['rows']]
                for i,row in enumerate(vals):
                    cells=t.rows[0].cells if i==0 else t.add_row().cells
                    for cell,text in zip(cells,row):
                        cell.text=str(text)
                        for p in cell.paragraphs:
                            p.paragraph_format.alignment=WD_ALIGN_PARAGRAPH.LEFT;p.paragraph_format.space_after=Pt(2)
                            for r in p.runs:r.font.size=Pt(8)
                widths=[1.45]+[1.9/(len(b['headers'])-1)]*(len(b['headers'])-1)
                for col,w in zip(t.columns,widths):col.width=Inches(w)
                for row in t.rows:
                    for cell,w in zip(row.cells,widths):cell.width=Inches(w)
                for i,row in enumerate(t.rows):
                    trPr=row._tr.get_or_add_trPr();trPr.append(OxmlElement('w:cantSplit'))
                    for cell in row.cells:
                        for p in cell.paragraphs:p.paragraph_format.keep_with_next=i<len(t.rows)-1
                d.add_paragraph().paragraph_format.space_after=Pt(1)
    for style in d.styles:
        for el in style.element.xpath('.//w:pBdr'):el.getparent().remove(el)
    for p in d.paragraphs:
        for el in p._p.xpath('./w:pPr/w:pBdr'):el.getparent().remove(el)
    d.core_properties.author=data['author'];d.core_properties.title=data['title'];d.core_properties.last_modified_by=data['author']
    d.save(ROOT.parent/'T1-B_Final_Paper_Deon_Hyskollari.docx')

if __name__=='__main__':
    data=json.loads((ROOT/'paper-content.json').read_text());plots();build_pdf(data);build_docx(data)
