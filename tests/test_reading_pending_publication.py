"""A pending batch must never publish obsolete pages or discard human work."""
import importlib.util
import json
import unittest
from pathlib import Path
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('reading_pending_publication',
    Path(__file__).resolve().parents[1] / 'scripts/publish-reading-refresh.py')
publisher = importlib.util.module_from_spec(spec)
spec.loader.exec_module(publisher)
BRANCH = 'automation/reading-catalogue-2026-10-21-123'


class PendingPublicationTests(unittest.TestCase):
    BOT_EMAIL = '41898282+github-actions[bot]@users.noreply.github.com'

    def check_case(self, *, behind=1, bot=True, paths=None, changed=False, failed=False, commit_email=None,
                   commits=None, mergeable=None):
        calls = []
        # El login del autor de la PR ya no decide nada (lo fija el token que abre la PR); lo que manda es quién
        # firma los commits. Por defecto los firma la carga aunque la abriera una credencial de usuario.
        commit_email = commit_email or self.BOT_EMAIL
        # Un commit de contenido normal (un solo padre). update-branch añadiría otro con dos padres (merge).
        commits = commits if commits is not None else [{'commit': {'author': {'email': commit_email}},
                                                        'parents': [{'sha': 'p0'}]}]
        pr = {'number': 674, 'headRefOid': 'a' * 40, 'baseRefName': 'main',
              'state': 'OPEN', 'author': {'is_bot': bot,
                  'login': 'app/github-actions' if bot else 'davidpd89'}}
        if mergeable:
            pr['mergeable'] = mergeable

        def gh(*args):
            calls.append(args)
            if args[:2] == ('repo', 'view'):
                return 'davidpd89/web-escritor'
            if args[:2] == ('pr', 'view'):
                return json.dumps({'headRefOid': 'b' * 40} if args[-1] == 'headRefOid' and changed else pr)
            if args[0] == 'api' and '/compare/' in args[-1]:
                return json.dumps({'behind_by': behind})
            if args[0] == 'api' and '/status?' in args[-1]:
                return json.dumps([{'statuses': [{'context': 'public-artifact-contract', 'state': 'failure' if failed else 'success'}]}])
            if args[0] == 'api' and '/commits' in args[-1]:
                return json.dumps([commits])
            if args[0] == 'api':
                return json.dumps([[{'filename': path} for path in
                    (paths if paths is not None else ['data/reading-catalogue.json',
                        'recomendaciones/libros/prueba/index.html'])]])
            if args[:2] == ('pr', 'close'):
                return ''
            raise AssertionError(args)

        return calls, gh

    def test_external_reviewer_status_does_not_mark_the_batch_red(self):
        """DeepSource o CodeRabbit en rojo no son la verificación del lote: se publica tal cual."""
        def status(*args):
            return json.dumps([{'statuses': [{'context': 'DeepSource: Python', 'state': 'failure'},
                                             {'context': 'CodeRabbit', 'state': 'error'},
                                             {'context': 'public-artifact-contract', 'state': 'success'}]}])
        with patch.object(publisher.publication, 'gh', side_effect=status):
            self.assertEqual(publisher.failed_checks('o/r', 's'), [])

    def test_own_failed_status_still_marks_the_batch_red(self):
        def status(*args):
            return json.dumps([{'statuses': [{'context': 'DeepSource: Python', 'state': 'failure'},
                                             {'context': 'reading-catalogue-publication', 'state': 'failure'}]},
                               {'statuses': [{'context': 'public-artifact-contract', 'state': 'failure'}]}])
        with patch.object(publisher.publication, 'gh', side_effect=status):
            self.assertEqual(publisher.failed_checks('o/r', 's'), ['public-artifact-contract', 'reading-catalogue-publication'])

    def test_own_failure_on_a_later_status_page_is_seen(self):
        """r22: más de 30 contextos; el fallo propio en la página 2 también tumba el lote."""
        llamadas = []

        def status(*args):
            llamadas.append(args)
            return json.dumps([{'statuses': [{'context': f'externo-{i}', 'state': 'success'} for i in range(100)]},
                               {'statuses': [{'context': 'public-artifact-contract', 'state': 'failure'}]}])
        with patch.object(publisher.publication, 'gh', side_effect=status):
            self.assertEqual(publisher.failed_checks('o/r', 's'), ['public-artifact-contract'])
        self.assertIn('--paginate', llamadas[0])

    def test_current_batch_resumes_without_closing_or_regenerating(self):
        calls, gh = self.check_case(behind=0)
        with patch.object(publisher.publication, 'gh', side_effect=gh), patch.object(publisher, 'run') as run:
            self.assertEqual(publisher.resume_pending(BRANCH), 'resumed')
        run.assert_called_once_with(BRANCH)
        self.assertFalse(any(c[:2] == ('pr', 'close') for c in calls))

    def test_stale_green_batch_is_carried_and_stays_open_until_replaced(self):
        # Run 41797609876: closing first and querying every source again lost the 100-book batch on a collision.
        calls, gh = self.check_case()
        with patch.object(publisher.publication, 'gh', side_effect=gh), patch.object(publisher, 'run') as run:
            self.assertEqual(publisher.resume_pending(BRANCH), 'carry')
        run.assert_not_called()
        self.assertFalse(any(c[:2] == ('pr', 'close') for c in calls))

    DATOS = ['data/reading-catalogue/libros/03.json', 'data/reading-authors.json', 'mapa-del-sitio/index.html',
             'assets/reading-covers/isbn-9788401000000.webp']

    def resume(self, *, versionado=False, **case):
        calls, gh = self.check_case(**case)
        with patch.object(publisher.publication, 'gh', side_effect=gh), patch.object(publisher, 'run') as run, \
                patch.object(publisher.publication.materializar, 'versionado', return_value=versionado):
            action = publisher.resume_pending(BRANCH)
        self.assertFalse(any(c[:2] == ('pr', 'close') for c in calls))
        return action, run

    def test_data_only_batch_behind_main_is_updated_not_rebuilt(self):
        """12-14/12: main avanza más rápido que dura la CI de la PR de datos; trasladarla cada vez que iba por
        detrás rehizo los mismos 994 libros cuatro veces sin fusionar ninguna. Tras el corte solo lleva datos."""
        action, run = self.resume(behind=7, paths=self.DATOS, mergeable='MERGEABLE')
        self.assertEqual(action, 'resumed')
        run.assert_called_once_with(BRANCH)

    def test_behind_batch_is_still_carried_when_updating_is_not_enough(self):
        casos = {'salida generada': dict(paths=self.DATOS + ['recomendaciones/libros/prueba/index.html'], mergeable='MERGEABLE'),
                 'conflicto': dict(paths=self.DATOS, mergeable='CONFLICTING'),
                 'sin calcular': dict(paths=self.DATOS, mergeable='UNKNOWN'),
                 'rojo': dict(paths=self.DATOS, mergeable='MERGEABLE', failed=True)}
        for nombre, caso in casos.items():
            with self.subTest(nombre):
                action, run = self.resume(behind=3, **caso)
                self.assertEqual(action, 'carry')
                run.assert_not_called()
        with self.subTest('antes del corte'):
            action, run = self.resume(behind=3, paths=self.DATOS, mergeable='MERGEABLE', versionado=True)
            self.assertEqual(action, 'carry')
            run.assert_not_called()

    def test_red_batch_is_regenerated_instead_of_retested(self):
        calls, gh = self.check_case(behind=0, failed=True)
        with patch.object(publisher.publication, 'gh', side_effect=gh), patch.object(publisher, 'run') as run:
            self.assertEqual(publisher.resume_pending(BRANCH), 'regenerate')
        run.assert_not_called()
        close = [c for c in calls if c[:2] == ('pr', 'close')]
        self.assertEqual(len(close), 1)
        self.assertFalse(any('--delete-branch' in c for c in calls))
        self.assertIn('public-artifact-contract', close[0][-1])

    def con_main(self, conclusion, **caso):
        """resume_pending con main-contratos en `conclusion` en main (None = sin ejecuciones legibles)."""
        calls, gh = self.check_case(**caso)

        def gh_con_runs(*args):
            if args[:2] == ('run', 'list'):
                if conclusion is None:
                    raise RuntimeError('sin gh')
                return json.dumps([{'databaseId': 1, 'status': 'completed', 'conclusion': conclusion,
                                    'headSha': 'c' * 40, 'createdAt': '2026-12-14T08:00:00Z'}])
            return gh(*args)
        with patch.object(publisher.publication, 'gh', side_effect=gh_con_runs), patch.object(publisher, 'run') as run:
            return publisher.resume_pending(BRANCH), calls, run

    def test_red_of_code_in_main_is_not_a_data_failure_and_touches_nothing(self):
        # 14/12: PR de datos roja + main-contratos rojo en main = rojo de CÓDIGO. Antes la PR se cerraba (y se volvía a
        # consultar a las fuentes) o se trasladaba para caer en la misma puerta. Ahora los datos no se tocan.
        # 24/12: solo si la PR ya está al día; si main avanzó, sus datos se trasladan al código nuevo sin cerrarla.
        for behind, accion in ((0, 'esperar_main'), (3, 'carry')):
            with self.subTest(behind=behind):
                action, calls, run = self.con_main('failure', behind=behind, failed=True)
                self.assertEqual(action, accion)
                run.assert_not_called()
                self.assertFalse(any(c[:2] == ('pr', 'close') for c in calls))

    def test_red_batch_with_green_or_unreadable_main_is_still_a_data_failure(self):
        for conclusion, accion in (('success', 'regenerate'), (None, 'regenerate')):
            with self.subTest(conclusion=conclusion):
                action, calls, run = self.con_main(conclusion, behind=0, failed=True)
                self.assertEqual(action, accion)
                self.assertEqual(len([c for c in calls if c[:2] == ('pr', 'close')]), 1)

    def test_green_batch_ignores_a_red_main(self):
        action, calls, run = self.con_main('failure', behind=0)
        self.assertEqual(action, 'resumed')

    def test_red_batch_behind_main_keeps_its_data_for_the_new_code(self):
        # 06/11: a test fixed in main afterwards must not cost the 181 accepted books of the red batch.
        calls, gh = self.check_case(behind=2, failed=True)
        with patch.object(publisher.publication, 'gh', side_effect=gh), patch.object(publisher, 'run') as run:
            self.assertEqual(publisher.resume_pending(BRANCH), 'carry')
        run.assert_not_called()
        self.assertFalse(any(c[:2] == ('pr', 'close') for c in calls))

    def test_batch_opened_under_a_user_token_is_still_the_bot_work(self):
        # Run 42945302882: una publicación lanzada en local abrió la propuesta generada bajo el login de usuario.
        # El autor de la PR no es github-actions, pero sus commits sí: se traslada, no se encalla cada noche.
        calls, gh = self.check_case(behind=1, bot=False)
        with patch.object(publisher.publication, 'gh', side_effect=gh), patch.object(publisher, 'run') as run:
            self.assertEqual(publisher.resume_pending(BRANCH), 'carry')
        run.assert_not_called()
        self.assertFalse(any(c[:2] == ('pr', 'close') for c in calls))

    def test_github_update_branch_merge_commit_is_not_human_work(self):
        # Run 42958539544: una propuesta del bot quedó BEHIND y run() llamó a update-branch; GitHub añadió un
        # merge «Merge branch 'main'…» firmado por su cuenta, no por bot_identity. Exigir que TODOS los commits
        # fueran del bot encallaba la carga cada noche. Ese merge (dos padres) es maquinaria: se traslada (carry).
        merge = {'commit': {'author': {'email': 'noreply@github.com'}}, 'parents': [{'sha': 'p1'}, {'sha': 'p2'}]}
        bot_commit = {'commit': {'author': {'email': self.BOT_EMAIL}}, 'parents': [{'sha': 'p0'}]}
        calls, gh = self.check_case(behind=1, commits=[bot_commit, merge])
        with patch.object(publisher.publication, 'gh', side_effect=gh), patch.object(publisher, 'run') as run:
            self.assertEqual(publisher.resume_pending(BRANCH), 'carry')
        run.assert_not_called()
        self.assertFalse(any(c[:2] == ('pr', 'close') for c in calls))

    def test_human_commit_alongside_a_merge_is_still_rejected(self):
        # Un merge de update-branch no blanquea un commit humano que sí aporta cambios (un solo padre): sigue
        # rechazándose para no cerrar ni regenerar trabajo de una persona.
        merge = {'commit': {'author': {'email': 'noreply@github.com'}}, 'parents': [{'sha': 'p1'}, {'sha': 'p2'}]}
        human = {'commit': {'author': {'email': 'davidpd89@users.noreply.github.com'}}, 'parents': [{'sha': 'p0'}]}
        calls, gh = self.check_case(behind=1, commits=[human, merge])
        with patch.object(publisher.publication, 'gh', side_effect=gh), patch.object(publisher, 'run') as run:
            with self.assertRaises(ValueError):
                publisher.resume_pending(BRANCH)
        run.assert_not_called()
        self.assertFalse(any(c[:2] == ('pr', 'close') for c in calls))

    def test_failed_publication_is_marked_on_its_commit(self):
        posted = []
        pr = {'number': 674, 'headRefOid': 'a' * 40, 'mergeStateStatus': 'CLEAN'}

        def gh(*args):
            return 'davidpd89/web-escritor' if args[:2] == ('repo', 'view') else json.dumps(pr)

        for exc, marked in ((RuntimeError('recommendations-browser-qa.yml failed'), True),
                            (publisher.publication.StaleMerge('main moved'), False),
                            (TimeoutError('CI timed out'), False)):
            with self.subTest(exc=type(exc).__name__):
                posted.clear()
                with patch.object(publisher.publication, 'gh', side_effect=gh),                         patch.object(publisher.publication, 'publish_generated', side_effect=exc),                         patch.object(publisher.publication, 'report_job', side_effect=lambda *a: posted.append(a)):
                    with self.assertRaises(type(exc)):
                        publisher.run(BRANCH)
                self.assertEqual(bool(posted), marked)

    def test_failure_is_also_marked_on_the_head_after_update_branch(self):
        """#1312: update-branch mueve la cabeza de H a M; el fallo va también en M, la que valida resume_pending."""
        posted, heads = [], iter(['h' * 40, 'm' * 40])

        def gh(*args):
            if args[:2] == ('repo', 'view'):
                return 'davidpd89/web-escritor'
            return json.dumps({'number': 674, 'headRefOid': next(heads), 'mergeStateStatus': 'CLEAN'})

        with patch.object(publisher.publication, 'gh', side_effect=gh), \
             patch.object(publisher.publication, 'publish_generated', side_effect=RuntimeError('content-index failed')), \
             patch.object(publisher.publication, 'report_job', side_effect=lambda *a: posted.append(a)):
            with self.assertRaises(RuntimeError):
                publisher.run(BRANCH)
        self.assertEqual([a[1] for a in posted], ['h' * 40, 'm' * 40])

    def test_human_or_non_generated_work_is_never_closed(self):
        # Un commit firmado por una persona (no por la carga) nunca se cierra ni se regenera, aunque la rama
        # tenga nombre de automatización; tampoco cambios fuera de la política de artefactos generados.
        for options in ({'commit_email': 'davidpd89@users.noreply.github.com'},
                        {'paths': ['scripts/build-reading-catalogue.py']},
                        {'paths': []}, {'changed': True}):
            with self.subTest(options=options):
                calls, gh = self.check_case(**options)
                with patch.object(publisher.publication, 'gh', side_effect=gh), patch.object(publisher, 'run') as run:
                    with self.assertRaises(ValueError):
                        publisher.resume_pending(BRANCH)
                run.assert_not_called()
                self.assertFalse(any(c[:2] == ('pr', 'close') for c in calls))

    def test_unrelated_branch_cannot_be_closed(self):
        with patch.object(publisher.publication, 'gh') as gh:
            with self.assertRaises(ValueError):
                publisher.resume_pending('research/catalogue')
        gh.assert_not_called()


if __name__ == '__main__':
    unittest.main()
