"""Read bounded public business tables from the two city publishers. Never run Office."""
from io import BytesIO, StringIO
from xml.etree import ElementTree
import re
from struct import unpack_from
from zipfile import ZipFile,BadZipFile

from .china import _key


def _xml(z,name):
    entry=z.getinfo(name)
    if entry.file_size>5_000_000 or entry.flag_bits&1:raise ValueError('unsupported XML')
    body=z.read(entry)
    if b'<!DOCTYPE' in body or b'<!ENTITY' in body:raise ValueError('unexpected declarations')
    return ElementTree.fromstring(body)


def office_table(raw):
    if len(raw)>10*1024*1024:raise ValueError('table too large')
    if raw.startswith(b'PK'):
        try:
            with ZipFile(BytesIO(raw)) as z:
                if len(z.infolist())>600:raise ValueError('parts')
                if 'word/document.xml' in z.namelist():
                    doc=_xml(z,'word/document.xml')
                    return [[''.join(t.text or '' for t in c.iterfind('.//{*}t')) for c in r.findall('{*}tc')]
                            for r in doc.iterfind('.//{*}tr')]
                strings=[''.join(t.text or '' for t in e.iterfind('.//{*}t'))
                         for e in _xml(z,'xl/sharedStrings.xml').findall('{*}si')] if 'xl/sharedStrings.xml' in z.namelist() else []
                rows=[]
                for r in _xml(z,'xl/worksheets/sheet1.xml').iterfind('.//{*}row'):
                    line=['']*40
                    for c in r.findall('{*}c'):
                        index=re.fullmatch(r'([A-Z])\d+',c.get('r',''))
                        if not index or c.find('{*}f') is not None:continue
                        v=c.findtext('{*}v','')
                        if c.get('t')=='s':
                            if not v.isdigit() or int(v)>=len(strings):raise ValueError('cell index')
                            v=strings[int(v)]
                        if c.get('t')=='inlineStr':
                            v=''.join(t.text or '' for t in c.iterfind('.//{*}t'))
                        line[ord(index[1])-65]=v.strip()
                    while line and not line[-1]:line.pop()
                    if line:rows.append(line)
                return rows
        except (ElementTree.ParseError,BadZipFile,KeyError,RuntimeError) as exc:
            raise ValueError('unreadable source') from exc
    if not raw.startswith(bytes.fromhex('d0cf11e0a1b11ae1')):raise ValueError('unsupported file type')
    from xlrd.compdoc import CompDoc
    compound=CompDoc(raw,logfile=StringIO())
    word=compound.get_named_stream('WordDocument')
    if not word or len(word)<430 or word[:2]!=b'\xec\xa5':raise ValueError('not Word 97')
    flags=unpack_from('<H',word,10)[0]
    if flags&0x8100:raise ValueError('encrypted document')
    # MS-DOC: read only the main story, in logical piece order. Never read deleted text.
    size=unpack_from('<I',word,76)[0]
    if not 0<size<=500000:raise ValueError('invalid main story')
    start,length=unpack_from('<II',word,418)
    table=compound.get_named_stream('1Table' if flags&512 else '0Table')
    if not table or start+length>len(table):raise ValueError('missing table')
    clx=table[start:start+length]
    while clx[:1]==b'\x01' and len(clx)>=3:
        clx=clx[3+int.from_bytes(clx[1:3],'little'):]
    if clx[:1]!=b'\x02' or len(clx)<9:raise ValueError('invalid piece map')
    length=int.from_bytes(clx[1:5],'little')
    count=(length-4)//12
    if length!=count*12+4 or length+5>len(clx) or not 0<count<=20000:raise ValueError('invalid piece count')
    split=unpack_from('<'+str(count+1)+'I',clx,5)
    blocks=[]
    for i in range(count):
        if split[i]>=size:break
        chars=min(size,split[i+1])-split[i]
        pos=unpack_from('<I',clx,5+4*(count+1)+8*i+2)[0]
        compressed=bool(pos&0x40000000)
        offset=(pos&0x3fffffff)//(2 if compressed else 1)
        final=offset+chars*(1 if compressed else 2)
        if chars<0 or final>len(word):raise ValueError('invalid piece')
        blocks.append(word[offset:final].decode('cp1252' if compressed else 'utf-16-le',errors='replace'))
    text=''.join(blocks)
    return [[_key(c.split('\r')[-1] if i==0 else c.replace('\r','')) for i,c in enumerate(line.split('\x07'))]
            for line in text.split('\x07\x07') if line.strip()]
