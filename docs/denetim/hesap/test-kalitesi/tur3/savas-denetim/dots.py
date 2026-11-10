import re,sys
x=open('<REPO>/assets/29oct2012/gameSettings_with_fixes.xml',encoding='utf-8').read()
for m in re.finditer(r'<item [^>]*?code="([^"]+)"[^>]*>(.*?)</item>', x, re.S):
    body=m.group(2)
    c=re.search(r'<consumable ([^>]*)>', body)
    if not c: continue
    if re.search(r'\bdot="(?!0")', c.group(1)) or (len(sys.argv)>1 and re.search(sys.argv[1], c.group(1))):
        ag=re.findall(r'<against [^>]*>', body)
        print(m.group(1), c.group(1)[:300], ag)
