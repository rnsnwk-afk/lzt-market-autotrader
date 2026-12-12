"""Выбор всех категорий, где Market разрешает добавление и перепродажу."""
import re


def permitted_categories(payload):
    if not isinstance(payload,dict): return []
    source=payload.get('categories')
    if isinstance(source,dict): source=list(source.values())
    if not isinstance(source,(list,tuple)): return []
    result=[]
    for row in source:
        if not isinstance(row,dict): continue
        name=row.get('category_name')
        if (isinstance(name,str) and re.fullmatch(r'[a-z][a-z0-9_-]{1,40}',name)
                and row.get('can_be_resold') in (1,True)
                and row.get('add_item_available') in (1,True)):
            result.append(name)
    return sorted(set(result))
