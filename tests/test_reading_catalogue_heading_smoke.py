"""El título compacto no rompe el esquema de encabezados ni los nombres de los controles."""
import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import reading_catalogue_store


def module(name, filename):
    spec=importlib.util.spec_from_file_location(name,ROOT/'scripts'/filename)
    loaded=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


class CatalogueHeadingSmoke(unittest.TestCase):
    def test_heading_and_field_names_on_first_and_continuation_pages(self):
        builder=module('catalogue_heading_builder','build-reading-catalogue.py')
        checker=module('catalogue_heading_checker','check-heading-structure.py')
        data=reading_catalogue_store.load(ROOT/'data/reading-catalogue.json')
        builder.index_categories(data, reparto=False)
        books=builder.published_books(data)[:8]
        template=(ROOT/'scripts/templates/reading-catalogue.html.tmpl').read_text(encoding='utf-8')
        scratch=ROOT/'.ci'
        scratch.mkdir(exist_ok=True)
        with patch.object(builder,'CATALOGUE_PAGE_SIZE',4), tempfile.TemporaryDirectory(prefix='catalogue-outline-',dir=scratch) as directory:
            tmp_path=Path(directory)
            ctx=builder.hub_context(data,books)
            for number in [1,2]:
                page=builder.render_hub(data,books,template,number,ctx)
                path=tmp_path/f'pagina-{number}.html'
                path.write_text(page,encoding='utf-8')
                self.assertEqual(checker.audit(path,tmp_path),[])


if __name__=='__main__':
    unittest.main()
