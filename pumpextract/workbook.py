"""兼容出图程序的参数表，含逐项依据和重跑保护。"""
import json
import os
import shutil
import uuid
from collections import Counter
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

from pumpgen.model import Pump
from pumpgen.workbook import content_last_rows, factor_for, parse_header
from .recognize import FIELDS

HEADERS = ['泵的设备位号', '设备质量(kg)', '螺栓孔个数', '方孔尺寸(mm)', '孔深度(mm)',
           '底板宽度(mm)', '底板孔x方向间距(mm)', '底板长度(mm)',
           '泵中心线y方向距底板距离(mm)', '底板孔y方向距边缘距离(mm)', '底板孔y方向间距(mm)',
           '基础顶标高(m)', '动力系数']
EXTRAS = ['设备名称', '泵型号', '地脚螺栓规格', '来源图纸', '识别状态', '待确认说明']
DESCRIPTIONS = ['同图成组位号保留一行。', '整机静载荷对应质量kg，不是单独泵体重量。',
                '两列对称孔的总数。', '方孔边长mm：按参考图片与厂家要求取较大值。',
                '按螺栓直径、长度查孔深表，并与厂家要求取较大值。',
                'A：底板横向宽度。', 'B：两列地脚孔中心距。', 'C：底板纵向长度，不是设备外形总长。',
                'D：出口中心线距底板泵端边；向底板内为正，向外为负。',
                'E：首排孔中心距底板泵端边。', 'F：纵向相邻孔排的中心距，须等排距。',
                '由项目填写，单位m；可为零、负数、小数。', '由项目填写，仅用于图纸标注。']
YELLOW, ORANGE = 'FFF2CC', 'FCE4D6'


def old_rows(path):
    if not path.exists():
        return []
    rows = []
    last_rows = content_last_rows(path)
    workbook = load_workbook(path, data_only=False)
    try:
        for sheet in workbook:
            header = next(sheet.iter_rows(min_row=1,max_row=1,max_col=256), [])
            mapping = {parse_header(c.value)[0]: (i, parse_header(c.value)[1])
                       for i,c in enumerate(header) if c.value is not None and parse_header(c.value)[0]}
            if 'tag' not in mapping:
                if last_rows[sheet.title]:
                    raise ValueError(f'已有pump.xlsx的工作表“{sheet.title}”不是泵参数表；请使用其他输出目录，原表未修改。')
                continue
            extra_map = {str(c.value):i for i,c in enumerate(header)
                         if c.value is not None and not parse_header(c.value)[0]}
            for cells in sheet.iter_rows(min_row=2,max_row=last_rows[sheet.title],max_col=256):
                values = {}
                comments = {}
                for key,(i,unit) in mapping.items():
                    cell = cells[i]
                    value = cell.value
                    if value is not None and key!='tag' and not isinstance(value,str):
                        value *= factor_for(key,unit)
                    values[key] = value
                    if cell.comment:
                        comments[key] = cell.comment.text
                if not any(v is not None for v in values.values()):
                    continue
                metadata = {key:cells[i].value for key,i in extra_map.items()}
                source_cell = cells[extra_map['来源图纸']] if '来源图纸' in extra_map else None
                source = source_cell.hyperlink.target if source_cell is not None and source_cell.hyperlink else ''
                rows.append({'values': values,'comments':comments,'metadata':metadata,'source':source})
    finally:
        workbook.close()
    return rows


def safe_text(cell, value):
    cell.value = value
    if isinstance(value,str) and value.startswith(('=', '+', '-', '@')):
        cell.data_type = 's'


def write_workbook(results, target, previous_report=None):
    target = Path(target)
    old = old_rows(target)
    old_tags = Counter(r['values'].get('tag') for r in old)
    old_sources = Counter(r['source'] for r in old if r['source'])
    new_tags = Counter(r.values.get('tag') for r in results if not r.skipped)
    history = (previous_report or {}).get('rows', [])
    history_tags = Counter(r.get('values',{}).get('tag') for r in history)
    history_by_source = {r.get('source'):r for r in history}
    extra_headers=EXTRAS.copy()
    for row in old:
        for key in row['metadata']:
            if key not in extra_headers:
                extra_headers.append(key)
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = '泵参数'
    sheet.append(HEADERS + extra_headers)
    sheet.freeze_panes = 'B2'
    sheet.row_dimensions[1].height = 64
    for i,cell in enumerate(sheet[1]):
        cell.font = Font(name='微软雅黑',bold=True,color='FFFFFF')
        cell.fill = PatternFill('solid',fgColor='245B78' if i<13 else '48664D')
        cell.alignment = Alignment(horizontal='center',vertical='center',wrap_text=True)
        cell.comment = Comment(DESCRIPTIONS[i] if i<13 else extra_headers[i-13], '参数说明')
        sheet.column_dimensions[cell.column_letter].width = (25 if i==0 else 16) if i<13 else (40 if i in (16,18) else 24)
    snapshot, preserved, used_old = [], [], set()

    def append(values, metadata, evidence, notes, source='', manual=None):
        row_index = sheet.max_row+1
        errors = [HEADERS[i] for i,key in enumerate(FIELDS) if values.get(key) is None]
        if all(values.get(k) is not None for k in FIELDS[:-2]):
            try:
                checked={k:values.get(k) for k in FIELDS}
                # 仅用于检查已提取尺寸之间的关系，不把临时值写入表格。
                checked['elevation_m']=checked['elevation_m'] if checked['elevation_m'] is not None else 0
                checked['dynamic_factor']=checked['dynamic_factor'] if checked['dynamic_factor'] is not None else 1
                Pump(**checked)
            except (ValueError,TypeError) as exc:
                notes.append('参数检查：'+str(exc))
                errors.append('参数关系')
        status = '待补充图纸参数' if any(values.get(k) is None for k in FIELDS[:-2]) else '图纸参数已提取'
        if errors and not any(values.get(k) is None for k in FIELDS[:-2]):
            status = '待填写项目参数' if any(values.get(k) is None for k in FIELDS[-2:]) else '参数需核对'
        if not errors:
            status = '参数齐全'
        if manual:
            notes.append('保留人工填写：'+'、'.join(manual))
        metadata['识别状态'] = status
        metadata['待确认说明'] = '；'.join(dict.fromkeys(notes + (['待填写：'+'、'.join(errors)] if errors else [])))
        for i,key in enumerate(FIELDS,1):
            cell = sheet.cell(row_index,i)
            # 用户已有公式原样保留，需用Excel重算；来自图纸的文字始终按文字写入。
            value = values.get(key)
            if key=='tag':
                safe_text(cell,value)
            else:
                cell.value = value
            cell.font = Font(name='微软雅黑',size=10)
            cell.alignment = Alignment(vertical='center',wrap_text=True)
            cell.number_format = '0.####' if i!=1 else 'General'
            if value is None:
                cell.fill = PatternFill('solid',fgColor=YELLOW)
            if manual and HEADERS[i-1] in manual:
                cell.fill = PatternFill('solid',fgColor=ORANGE)
            text = evidence.get(key, DESCRIPTIONS[i-1])
            if text:
                cell.comment = Comment(text,'DWG提取依据')
        for i,key in enumerate(extra_headers,14):
            safe_text(sheet.cell(row_index,i),metadata.get(key,''))
            sheet.cell(row_index,i).alignment = Alignment(vertical='center',wrap_text=True)
        if source:
            sheet.cell(row_index,17).hyperlink = source
            sheet.cell(row_index,17).style = 'Hyperlink'
            sheet.cell(row_index,17).comment = Comment(source,'来源图纸')
        sheet.row_dimensions[row_index].height = 42
        return row_index

    for result in results:
        if result.skipped:
            continue
        tag, source = result.values.get('tag'),result.source
        notes = result.notes.copy()
        if result.error:
            notes.append(result.error)
        matches = [(i,r) for i,r in enumerate(old) if source and r['source']==source and old_sources[source]==1]
        if not matches and tag and old_tags[tag]==1 and new_tags[tag]==1:
            matches = [(i,r) for i,r in enumerate(old) if r['values'].get('tag')==tag]
        values, evidence, manual = result.values.copy(),result.evidence.copy(),[]
        metadata = {'设备名称':result.name,'泵型号':result.model,'地脚螺栓规格':result.bolts,
                    '来源图纸':Path(source).name}
        baseline = history_by_source.get(source)
        if not baseline and tag and history_tags[tag]==1:
            baseline = next(r for r in history if r.get('values',{}).get('tag')==tag)
        manual_notes=(baseline or {}).get('manual_notes',[]).copy()
        if matches:
            old_index,old_row=matches[0]
            used_old.add(old_index)
            for key in FIELDS:
                current = old_row['values'].get(key)
                if current is None:
                    continue
                is_manual = key in FIELDS[-2:] or not baseline or current != baseline.get('values',{}).get(key)
                if is_manual:
                    if key not in FIELDS[-2:]:
                        manual.append(HEADERS[FIELDS.index(key)])
                        if current != values.get(key):
                            notes.append(f'{HEADERS[FIELDS.index(key)]}：保留人工值{current}，本次图纸/查表值{values.get(key)}')
                    values[key] = current
                    evidence[key] = old_row['comments'].get(key,'人工填写保留') + '\n本次提取依据：'+result.evidence.get(key,'项目填写')
            old_note = old_row['metadata'].get('待确认说明')
            if old_note and (not baseline or old_note != baseline.get('written_notes')):
                manual_notes=[str(old_note)]
            for key,value in old_row['metadata'].items():
                if key not in EXTRAS:
                    metadata[key]=value
        notes.extend('保留备注：'+note for note in manual_notes)
        if tag and new_tags[tag]>1:
            notes.append('同批位号重复，保留各图记录，请核对版本或重复文件')
        row=append(values,metadata,evidence,notes,source,manual)
        item=asdict(result)
        item.update(excel_row=row,written_values=values,written_notes=sheet.cell(row,19).value,
                    manual_notes=manual_notes)
        snapshot.append(item)
    for i,old_row in enumerate(old):
        if i in used_old:
            continue
        row=append(old_row['values'],old_row['metadata'],old_row['comments'],
                   ['本次未匹配到唯一来源，保留旧记录，请核对是否已删除图纸或位号重复'],old_row['source'])
        preserved.append({'row':row,'tag':old_row['values'].get('tag')})
    sheet.auto_filter.ref = sheet.dimensions
    positive=DataValidation(type='decimal',operator='greaterThan',formula1=0,allow_blank=True)
    positive.showErrorMessage=True
    positive.error='请输入大于0的数字。'
    sheet.add_data_validation(positive)
    last=max(sheet.max_row,1000)
    for col in ('B','D','E','F','G','H','K','M'):
        positive.add(f'{col}2:{col}{last}')
    holes=DataValidation(type='custom',formula1='AND(ISNUMBER(C2),C2=INT(C2),C2>=4,C2<=200,MOD(C2,2)=0)',allow_blank=True)
    holes.showErrorMessage=True
    holes.error='请输入4～200之间的偶数。'
    sheet.add_data_validation(holes)
    holes.add(f'C2:C{last}')
    target.parent.mkdir(parents=True,exist_ok=True)
    staged=target.with_name('.'+target.stem+'-'+uuid.uuid4().hex+'.xlsx')
    backup=None
    try:
        workbook.save(staged)
        workbook.close()
        check=load_workbook(staged,read_only=True)
        try:
            if check.active.max_row != sheet.max_row:
                raise ValueError('输出Excel行数校验失败')
        finally:
            check.close()
        if target.exists():
            stamp=datetime.now().strftime('%Y%m%d-%H%M%S-%f')
            backup=target.with_name(f'{target.stem}.backup-{stamp}.xlsx')
            shutil.copy2(target,backup)
        os.replace(staged,target)
    except PermissionError as exc:
        raise PermissionError(f'无法写入 {target}，请关闭正在打开该文件的Excel后重试；原表保持不变。') from exc
    finally:
        if staged.exists():
            staged.unlink()
    return {'rows':snapshot,'preserved_unmatched':preserved,'backup':str(backup) if backup else None,
            'excel_rows':sheet.max_row-1}
