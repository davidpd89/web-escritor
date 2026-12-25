import re,random,glob,json
r=random.Random(20261225)
def locs(fs):
    o=[]
    for f in fs:
        o+=re.findall(r'<loc>([^<]*)',open(f,encoding='utf8').read())
    return o
L=locs(glob.glob('sitemap-libros-*.xml'));A=locs(glob.glob('sitemap-autores*.xml'));E=locs(['sitemap-editoriales.xml'])
L=sorted(u for u in L if u.count('/')>=5)
A=sorted(u for u in A if u.rstrip('/').count('/')>=4)
E=sorted(u for u in E if u.rstrip('/').count('/')>=4)
print(len(L),len(A),len(E))
m={'libro':r.sample(L,80),'autor':r.sample(A,40),'editorial':r.sample(E,20)}
json.dump(m,open('muestra.json','w'),indent=0)
for k in m:print(k,m[k][:3])
