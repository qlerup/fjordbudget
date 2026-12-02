"""Browser regressions against a temporary database; pip install playwright."""
import re
import logging
import sys
import tempfile
import threading
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import create_app
from db import connect
from playwright.sync_api import sync_playwright, expect
from werkzeug.serving import make_server


class UITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        logging.getLogger('werkzeug').setLevel(logging.ERROR)
        cls.temp=tempfile.TemporaryDirectory()
        cls.app=create_app({'DATA_DIR':cls.temp.name,'TESTING':True,'AUTH_MODE':'local'})
        cls.server=make_server('127.0.0.1',0,cls.app,threaded=True)
        cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True)
        cls.thread.start()
        cls.url=f'http://localhost:{cls.server.server_port}'
        cls.pw=sync_playwright().start()
        cls.browser=cls.pw.chromium.launch()

    @classmethod
    def tearDownClass(cls):
        cls.browser.close();cls.pw.stop();cls.server.shutdown();cls.thread.join();cls.temp.cleanup()

    def setUp(self):
        self.context=self.browser.new_context(viewport={'width':1440,'height':1050})
        self.page=self.context.new_page()
        self.errors=[]
        self.page.on('pageerror',lambda error:self.errors.append(str(error)))
        self.page.goto(self.url)
        expect(self.page.locator('#appContent')).to_be_visible()

    def tearDown(self):
        self.assertEqual(self.errors,[])
        self.context.close()

    def test_connected_bank_hides_demo_and_overrides_saved_source(self):
        from db import connect
        db_path=self.app.extensions['db_path']
        expect(self.page.locator('.mode-switch')).to_be_visible()
        with connect(db_path) as db:
            db.execute("INSERT INTO connections VALUES ('demo-hide-test','Test Bank','unused','2027-12-31','2026-10-02')")
        try:
            # A bank connected in another tab is detected on refresh too.
            self.page.locator('#currency').select_option('EUR')
            expect(self.page.locator('.mode-switch')).to_be_hidden()
            expect(self.page.locator('#demoNotice')).to_be_hidden()
            self.assertEqual(self.page.evaluate("localStorage.getItem('fjordbudget-source')"),'live')
            self.page.evaluate("localStorage.setItem('fjordbudget-source','demo')")
            self.page.reload()
            expect(self.page.locator('#appContent')).to_be_visible()
            expect(self.page.locator('.mode-switch')).to_be_hidden()
            expect(self.page.locator('#demoNotice')).to_be_hidden()
            self.assertEqual(self.page.evaluate("localStorage.getItem('fjordbudget-source')"),'live')
            expect(self.page.locator('#accountCount')).to_have_text('0')
        finally:
            with connect(db_path) as db:
                db.execute("DELETE FROM connections WHERE id='demo-hide-test'")
        self.page.reload()
        expect(self.page.locator('#appContent')).to_be_visible()
        expect(self.page.locator('.mode-switch')).to_be_visible()

    def test_house_option_switches(self):
        for width in (390, 1440):
            self.page.set_viewport_size({'width':width,'height':900})
            self.page.get_by_role('button',name='Opsparingsmål',exact=True).click()
            self.page.locator('#newHouseGoal').click()
            for key in ('insurance_cost','advisor_cost'):
                switch=self.page.locator('#'+key+'Enabled')
                label=switch.locator('..')
                price=self.page.locator('#'+key)
                expect(price).to_be_hidden()
                label.click()
                expect(switch).to_be_checked()
                expect(price).to_be_visible()
                track=label.locator('.setting-switch').bounding_box()
                self.assertLessEqual(track['x']+track['width'],width)
                switch.press('Space')
                expect(price).to_be_hidden()
            self.page.locator('#savingsDialog [data-close]').first.click()

    def test_savings_goals_create_edit_source_switch_and_delete(self):
        # Browser tests share a database; do not depend on an earlier test's goals.
        with connect(self.app.extensions['db_path']) as db:
            db.execute("DELETE FROM savings_goals WHERE source='demo'")
        self.page.set_viewport_size({'width':390,'height':844})
        self.page.get_by_role('button',name='Opsparingsmål',exact=True).click()
        expect(self.page.locator('#savingsList')).to_contain_text('Hvad drømmer du om?')
        expect(self.page.locator('#month')).to_be_hidden()
        self.page.locator('#newSavingsGoal').click()
        self.page.locator('#savingsName').fill('Ferie <familie>')
        self.page.locator('#savingsAmount').press_sequentially('25000,50')
        expect(self.page.locator('#savingsAmount')).to_have_value('25.000,50')
        expect(self.page.locator('#deadlineMonth')).to_be_visible()
        year=self.page.evaluate('new Date().getFullYear()')
        self.assertEqual(self.page.locator('#deadlineYear option').all_text_contents(),
                         [str(value) for value in range(year,year+11)])
        self.page.locator('#deadlineYear').select_option(str(date.today().year+1))
        self.page.locator('#deadlineMonth').select_option('07')
        filters=self.page.locator('#savingsAnalysisAccountChoices input[type=checkbox]')
        expect(filters).to_have_count(3)
        self.assertEqual(self.page.locator('#savingsAnalysisAccountChoices input:checked').count(),0)
        self.page.locator('#savingsAnalysisAccountChoices input[value="demo-daily"]').check()
        self.page.locator('#savingsAnalysisAccountChoices input[value="demo-bills"]').check()
        self.page.locator('#savingsForm button[type=submit]').click()
        expect(self.page.locator('.savings-card')).to_contain_text('Ferie <familie>')
        expect(self.page.locator('.savings-target')).to_contain_text('25.000,50')
        expect(self.page.locator('.savings-deadline')).to_have_text(f'Senest juli {date.today().year+1}')
        self.page.reload()
        self.page.get_by_role('button',name='Opsparingsmål',exact=True).click()
        self.page.locator('[data-edit-savings]').click()
        expect(self.page.locator('#savingsAmount')).to_have_value('25.000,50')
        expect(self.page.locator('#deadlineYear')).to_have_value(str(date.today().year+1))
        expect(self.page.locator('#deadlineMonth')).to_have_value('07')
        expect(self.page.locator('#savingsAnalysisAccountChoices input[value="demo-daily"]')).to_be_checked()
        expect(self.page.locator('#savingsAnalysisAccountChoices input[value="demo-bills"]')).to_be_checked()
        expect(self.page.locator('#savingsAnalysisAccountChoices input[value="demo-save"]')).not_to_be_checked()
        self.page.locator('#savingsAnalysisAccountChoices input[value="demo-daily"]').uncheck()
        self.page.locator('#savingsName').fill('Ny bil')
        self.page.locator('#savingsForm button[type=submit]').click()
        expect(self.page.locator('.savings-card h3')).to_have_text('Ny bil')
        expect(self.page.locator('.savings-card')).to_contain_text('Spareforslag fra: Budgetkonto')
        self.assertNotIn('Spareforslag fra: Lønkonto',self.page.locator('.savings-card').inner_text())
        self.page.locator('[data-source="live"]').click()
        expect(self.page.locator('#savingsList')).to_contain_text('Hvad drømmer du om?')
        self.page.locator('[data-source="demo"]').click()
        expect(self.page.locator('.savings-card h3')).to_have_text('Ny bil')
        self.page.locator('[data-delete-savings]').click()
        self.page.locator('[data-close="savingsDeleteDialog"]').click()
        expect(self.page.locator('.savings-card')).to_have_count(1)
        self.page.locator('[data-delete-savings]').click()
        self.page.locator('#savingsDeleteForm button[type=submit]').click()
        expect(self.page.locator('#savingsList')).to_contain_text('Hvad drømmer du om?')
        self.assertLessEqual(self.page.evaluate('document.documentElement.scrollWidth'),390)
        self.page.get_by_role('button',name='Mit budget',exact=True).click()
        expect(self.page.locator('#month')).to_be_visible()

    def test_savings_timing_starts_next_month_and_handles_deadline_this_month(self):
        db_path=self.app.extensions['db_path']
        month_number=date.today().year*12+date.today().month-1
        year,month0=divmod(month_number+4,12)
        with connect(db_path) as db:
            goal_id=db.execute('''INSERT INTO savings_goals(source,currency,name,target_amount,saved_amount,deadline)
                VALUES ('demo','DKK','Timing regression',10000000,5110218,?)''',
                (f'{year:04d}-{month0+1:02d}',)).lastrowid
            db.execute("INSERT INTO savings_goal_analysis_accounts VALUES (?,'demo-daily')",(goal_id,))
        try:
            self.page.locator('.nav-item[data-view="savings"]').click()
            card=self.page.locator('.savings-card').filter(has=self.page.get_by_role('heading',name='Timing regression'))
            expect(card.locator('.goal-timing')).to_contain_text('(4 måneder)')
            expect(card.locator('.goal-timing')).to_contain_text('Denne måneds opsparing regnes som en del af den nuværende saldo.')
            expect(card.locator('.goal-numbers')).to_contain_text('12.224 kr.')
            for width in (320,1440):
                self.page.set_viewport_size({'width':width,'height':1050})
                self.assertTrue(card.evaluate('e=>e.scrollWidth<=e.clientWidth+1'))
            with connect(db_path) as db:
                db.execute('UPDATE savings_goals SET deadline=? WHERE id=?',(date.today().strftime('%Y-%m'),goal_id))
            self.page.reload()
            self.page.locator('.nav-item[data-view="savings"]').click()
            expect(card.locator('.goal-status')).to_contain_text('Målet har deadline denne måned')
            expect(card.locator('.goal-status')).to_contain_text('48.897,82 kr.')
            expect(card.locator('.goal-numbers')).to_have_count(0)
            expect(card.locator('.suggestion-goal-impact')).to_have_count(0)
        finally:
            with connect(db_path) as db:
                db.execute('DELETE FROM savings_goals WHERE id=?',(goal_id,))

    def test_savings_monthly_skip_replacement_reload_undo_and_mobile(self):
        from datetime import timedelta
        db_path = self.app.extensions['db_path']
        previous_end = date.today().replace(day=1) - timedelta(days=1)
        previous_start = previous_end.replace(day=1)
        names = ['Skip Cafe <familie> & venner', 'Skip Butik B', 'Skip Butik C', 'Skip Butik D']
        goal_id = None
        with connect(db_path) as db:
            for index, name in enumerate(names):
                for month_offset in range(1,5):
                    number=date.today().year*12+date.today().month-1-month_offset
                    year,month0=divmod(number,12)
                    for visit in range(2):
                        db.execute('''INSERT INTO transactions(account_id,external_id,booked_on,description,
                                  amount,currency,category,merchant) VALUES ('demo-daily',?,?,?,?,'DKK','Fritid',?)''',
                                   (f'ui-skip-{index}-{month_offset}-{visit}', f'{year:04d}-{month0+1:02d}-01', name,
                                    -(1000000-index*100000), name))
            db.execute('''INSERT INTO transactions(account_id,external_id,booked_on,description,amount,currency,category)
                          VALUES ('demo-daily','ui-skip-income',?,'Løn',100000000,'DKK','Indkomst')''',
                       (previous_start.isoformat(),))
        try:
            self.page.get_by_role('button',name='Opsparingsmål',exact=True).click()
            self.page.locator('#newSavingsGoal').click()
            self.page.locator('#savingsName').fill('Skip UI mål')
            self.page.locator('#savingsAmount').fill('1000')
            self.page.locator('#deadlineYear').select_option(str(date.today().year+1))
            self.page.locator('#deadlineMonth').select_option('12')
            self.page.locator('#savingsAnalysisAccountChoices input[value="demo-daily"]').check()
            self.page.locator('#savingsForm button[type=submit]').click()
            card = self.page.locator('.savings-card').filter(has=self.page.get_by_role('heading',name='Skip UI mål',exact=True))
            expect(card).to_be_visible()
            expect(card.locator('.suggestion-history')).to_contain_text('måneders historik')
            expect(card.locator('.goal-suggestions')).to_contain_text('Hvis du stopper med at handle her')
            expect(card.locator('.goal-suggestions')).not_to_contain_text('ét besøg færre')
            expect(card.locator('.suggestion-goal-impact').first).to_contain_text('tættere på Skip UI mål')
            with connect(db_path) as db:
                goal_id = db.execute("SELECT id FROM savings_goals WHERE name='Skip UI mål'").fetchone()[0]
            count=card.locator('[data-skip-suggestion]').count()
            self.assertGreaterEqual(count,4)
            expect(card.locator('.goal-suggestion-count')).to_have_text(f'Der er fundet {count} relevante forslag.')
            expect(card.locator('.goal-more-suggestions')).to_be_visible()
            extra=card.locator('.goal-more-suggestions [data-skip-suggestion]').first
            expect(extra).not_to_be_visible()
            card.locator('.goal-more-suggestions summary').click()
            expect(extra).to_be_visible()
            for width in (390,1440):
                self.page.set_viewport_size({'width':width,'height':1050})
                self.assertTrue(card.evaluate('e=>e.scrollWidth<=e.clientWidth+1'))
                folder=Path(__file__).resolve().parents[1]/'test-results'
                folder.mkdir(exist_ok=True)
                card.screenshot(path=str(folder/f'all-savings-suggestions-{width}.png'))
            card.locator('.goal-more-suggestions summary').click()
            expect(extra).not_to_be_visible()
            expect(card.locator('.goal-suggestions')).to_contain_text(names[0])
            card.locator('[data-skip-suggestion]').first.click()
            self.page.locator('#savingsSkipDialog [value="month"]').click()
            expect(card.locator('.goal-skipped')).to_contain_text(names[0])
            expect(card.locator('.goal-suggestions')).not_to_contain_text(names[0])
            expect(card.locator('.goal-suggestions')).to_contain_text(names[3])
            expect(card.locator('[data-skip-suggestion]')).to_have_count(count-1)
            self.page.reload()
            self.page.get_by_role('button',name='Opsparingsmål',exact=True).click()
            expect(card.locator('.goal-suggestions')).not_to_contain_text(names[0])
            card.locator('.goal-skipped summary').click()
            expect(card.locator('[data-restore-suggestion]')).to_be_visible()
            for width in (390,1440):
                self.page.set_viewport_size({'width':width,'height':1050})
                self.assertTrue(card.evaluate('e=>e.scrollWidth<=e.clientWidth+1'))
                folder = Path(__file__).resolve().parents[1] / 'test-results'
                folder.mkdir(exist_ok=True)
                card.screenshot(path=str(folder/f'savings-monthly-skips-{width}.png'))
            card.locator('[data-restore-suggestion]').click()
            expect(card.locator('.goal-suggestions')).to_contain_text(names[0])
            expect(card.locator('.goal-skipped')).to_have_count(0)
        finally:
            with connect(db_path) as db:
                db.execute("DELETE FROM transactions WHERE external_id LIKE 'ui-skip-%'")
                if goal_id is not None:
                    db.execute('DELETE FROM savings_goals WHERE id=?',(goal_id,))

    def test_savings_goal_can_follow_account_balance_live(self):
        self.page.set_viewport_size({'width':390,'height':844})
        self.page.get_by_role('button',name='Opsparingsmål',exact=True).click()
        self.page.locator('#newSavingsGoal').click()
        self.page.locator('#savingsName').fill('Live konto mål')
        self.page.locator('#savingsAmount').fill('100000')
        self.page.locator('#savingsAccount').select_option('demo-save')
        expect(self.page.locator('#savingsManualAmountFields')).to_be_hidden()
        expect(self.page.locator('#savingsAccountHint')).to_contain_text('Aktuel saldo:')
        expect(self.page.locator('#savingsAccountHint')).to_contain_text('Målet følger saldoen automatisk')
        self.page.locator('#deadlineYear').select_option(str(date.today().year+1))
        self.page.locator('#deadlineMonth').select_option('12')
        self.page.locator('#savingsForm button[type=submit]').click()

        card=self.page.locator('.savings-card').filter(has_text='Live konto mål')
        expect(card).to_be_visible()
        expect(card.locator('.savings-account-source')).to_contain_text('Følger Opsparing live')
        expect(card.locator('.savings-target')).to_contain_text('68.400,00')

        card.locator('[data-edit-savings]').click()
        expect(self.page.locator('#savingsAccount')).to_have_value('demo-save')
        self.page.locator('#savingsAccount').select_option('')
        expect(self.page.locator('#savingsManualAmountFields')).to_be_visible()
        expect(self.page.locator('#savingsSavedAmount')).to_have_value('0,00')
        self.page.locator('#savingsForm button[type=submit]').click()

        card=self.page.locator('.savings-card').filter(has_text='Live konto mål')
        expect(card.locator('.savings-account-source')).to_have_count(0)
        card.locator('[data-delete-savings]').click()
        self.page.locator('#savingsDeleteForm button[type=submit]').click()
        expect(self.page.locator('.savings-card').filter(has_text='Live konto mål')).to_have_count(0)

    def test_budget_suggestion_dialog_uses_transaction_history(self):
        self.page.get_by_role('button',name='Mit budget',exact=True).click()
        expect(self.page.locator('#suggestBudget')).to_be_visible()
        self.page.locator('#suggestBudget').click()
        expect(self.page.locator('#budgetSuggestionDialog')).to_be_visible()
        expect(self.page.locator('#budgetSuggestionIntro')).to_contain_text('måneder')
        expect(self.page.locator('#budgetSuggestionFields input')).to_have_count(8)
        expect(self.page.get_by_text('5 % buffer',exact=False)).to_be_visible()
        first=self.page.locator('#budgetSuggestionFields input').first
        expect(first).to_be_editable()
        self.page.locator('[data-close="budgetSuggestionDialog"]').first.click()
        expect(self.page.locator('#budgetSuggestionDialog')).not_to_be_visible()

    def test_budget_category_create_delete_and_reload(self):
        self.page.set_viewport_size({'width':390,'height':844})
        self.page.locator('[data-view="budget"]').first.click()
        self.page.locator('#newBudgetCategoryName').fill('Ferie <familie>')
        self.page.locator('#budgetCategoryCreateForm button').click()
        expect(self.page.locator('#budgetFull')).to_contain_text('Ferie <familie>')
        self.page.locator('.full-budget .edit-budget').click()
        expect(self.page.get_by_label('Budget for Ferie <familie>', exact=True)).to_be_visible()
        self.page.get_by_label('Budget for Ferie <familie>', exact=True).fill('1234')
        self.page.locator('#budgetForm button[type=submit]').click()
        expect(self.page.locator('#budgetDialog')).not_to_be_visible()
        self.page.reload()
        self.page.locator('[data-view="budget"]').first.click()
        button=self.page.get_by_role('button',name='Fjern budgetkategori Ferie <familie>',exact=True)
        button.click()
        self.page.locator('[data-close="budgetCategoryDeleteDialog"]').click()
        expect(button).to_be_visible()
        button.click()
        self.page.locator('#budgetCategoryDeleteForm button[type=submit]').click()
        expect(self.page.locator('#budgetCategoryDeleteDialog')).not_to_be_visible()
        expect(button).to_have_count(0)
        self.page.reload()
        self.page.locator('[data-view="budget"]').first.click()
        expect(button).to_have_count(0)
        self.assertLessEqual(self.page.evaluate('document.documentElement.scrollWidth'),390)

    def test_account_setup_after_bank_sync_and_no_repeat_after_save(self):
        data=self.app.test_client().get('/api/dashboard?source=demo').json
        data['accounts'][0]['custom_name']='Already named'
        def dashboard(route):
            route.fulfill(json=data)
        def save(route):
            names=route.request.post_data_json['names']
            for account in data['accounts']:
                if account['id'] in names:
                    account['custom_name']=names[account['id']]
                    account['name']=names[account['id']]
            route.fulfill(json={'ok':True})
        self.page.route('**/api/dashboard?*',dashboard)
        self.page.route('**/api/accounts/setup',save)
        self.page.route('**/api/accounts/manage?pending=1',lambda route:route.fulfill(json={'items':[]}))
        calls=[]
        def sync(route):
            calls.append(route.request.method)
            route.fulfill(json={'running':False,'message':'Fetched','error':False})
        self.page.route('**/api/sync',sync)
        self.page.set_viewport_size({'width':390,'height':844})
        self.page.goto(self.url+'/?bank_result=connected')
        expect(self.page.locator('#accountSetupDialog')).to_be_visible()
        self.assertIn('POST',calls)
        expect(self.page.locator('#accountSetupFields input')).to_have_count(2)
        expect(self.page.locator('#accountSetupFields')).to_contain_text('9036')
        self.assertEqual(self.page.locator('#accountSetupDialog').evaluate('(el)=>el.scrollWidth<=el.clientWidth'),True)
        self.page.locator('#setupAccount0').fill('Bills')
        self.page.locator('#setupAccount1').fill('Savings')
        self.page.locator('#saveAccountSetup').click()
        expect(self.page.locator('#accountSetupDialog')).not_to_be_visible()
        self.page.reload()
        expect(self.page.locator('#appContent')).to_be_visible()
        expect(self.page.locator('#accountSetupDialog')).not_to_be_visible()

    def test_longest_history_popup_shows_oldest_date_and_count(self):
        self.page.evaluate("showHistoryImport({accounts:1,transactions:42,earliest_date:'2024-01-15',latest_date:'2026-10-07'})")
        expect(self.page.locator('#historyImportDialog')).to_be_visible()
        expect(self.page.locator('#historyImportText')).to_contain_text('15. januar 2024')
        expect(self.page.locator('#historyImportDetail')).to_contain_text('42 bogførte posteringer')
        self.page.get_by_role('button',name='Fortsæt',exact=True).click()
        expect(self.page.locator('#historyImportDialog')).not_to_be_visible()

    def test_last_sync_timestamp_is_shown_below_refresh_button(self):
        data=self.app.test_client().get('/api/dashboard?source=demo').json
        data['has_bank_connections']=False
        for account in data['accounts']:
            account['synced_at']='2026-10-07T13:22:00+00:00'
        self.page.route('**/api/dashboard?source=live*',lambda route:route.fulfill(json=data))
        self.page.locator('[data-source="live"]').click()
        expect(self.page.locator('#lastSyncText')).to_be_visible()
        expect(self.page.locator('#lastSyncText')).to_contain_text('Senest opdateret:')
        expect(self.page.locator('#lastSyncText')).to_contain_text('7. okt. 2026')
        expect(self.page.locator('#lastSyncText')).to_contain_text('kl.')

    def test_account_manager_can_toggle_accounts_on_mobile(self):
        accounts=[
            {'id':'a1','name':'Lønkonto','custom_name':None,'bank':'Test Bank','last4':'1111','currency':'DKK','balance':10000,'synced_at':None,'included':1,'selection_pending':0,'connected':1},
            {'id':'a2','name':'Ekstra konto','custom_name':None,'bank':'Test Bank','last4':'2222','currency':'DKK','balance':20000,'synced_at':None,'included':0,'selection_pending':0,'connected':1},
        ]
        saved=[]
        def manage(route):
            if route.request.method=='PUT':
                saved.append(route.request.post_data_json)
                route.fulfill(json={'ok':True,'active':1})
            else:
                route.fulfill(json={'items':accounts})
        self.page.route('**/api/accounts/manage',manage)
        self.page.set_viewport_size({'width':390,'height':844})
        self.page.locator('[data-source="live"]').click()
        expect(self.page.locator('#manageAccountsButton')).to_be_hidden()
        self.page.locator('nav [data-view="accounts"]').click()
        expect(self.page.locator('#manageAccountsButton')).to_be_visible()
        self.page.locator('#manageAccountsButton').click()
        expect(self.page.locator('#accountVisibilityDialog')).to_be_visible()
        expect(self.page.locator('#accountVisibilityFields [data-account-visible]')).to_have_count(2)
        self.page.locator('label[for="visibleAccount0"]').click()
        self.page.locator('label[for="visibleAccount1"]').click()
        expect(self.page.locator('[data-account-visible="a1"]')).not_to_be_checked()
        expect(self.page.locator('[data-account-visible="a2"]')).to_be_checked()
        self.page.locator('#saveAccountVisibility').click()
        expect(self.page.locator('#accountVisibilityDialog')).not_to_be_visible()
        self.assertTrue(saved)
        self.assertEqual(saved[-1]['included'],{'a1':False,'a2':True})
    def test_category_create_budget_delete_and_mobile(self):
        self.page.set_viewport_size({'width':390,'height':844})
        self.page.locator('nav [data-view="categories"]').click()
        self.page.locator('#newCategoryName').fill('Holiday <test>')
        self.page.get_by_role('button',name='Tilføj kategori',exact=True).click()
        expect(self.page.locator('#categoryList')).to_contain_text('Holiday <test>')
        merchant_required=self.page.get_by_label('Kræver forhandler for Holiday <test>',exact=True)
        expect(merchant_required).to_be_checked()
        merchant_required.click(force=True)
        expect(merchant_required).not_to_be_checked()
        expect(self.page.locator('#toast')).to_have_text('Forhandler er ikke længere påkrævet')
        link=self.page.get_by_label('Budgetkategori for Holiday <test>',exact=True)
        expect(link).to_have_value('')
        link.select_option('Fritid')
        expect(self.page.locator('#toast')).to_have_text('Budgettilknytning gemt')
        self.assertLessEqual(self.page.evaluate('document.documentElement.scrollWidth'),390)
        self.page.locator('[data-view="budget"]').first.click()
        self.page.locator('.full-budget .edit-budget').click()
        expect(self.page.get_by_label('Budget for Holiday <test>')).to_have_count(0)
        expect(self.page.get_by_label('Budget for Fritid',exact=True)).to_be_visible()
        self.page.keyboard.press('Escape')
        self.page.locator('nav [data-view="categories"]').click()
        self.page.get_by_role('button',name='Slet Holiday <test>',exact=True).click()
        self.page.get_by_role('button',name='Flyt og slet',exact=True).click()
        expect(self.page.locator('#categoryDeleteDialog')).not_to_be_visible()
        expect(self.page.locator('#categoryList')).not_to_contain_text('Holiday <test>')
        self.page.reload()
        self.page.locator('nav [data-view="categories"]').click()
        expect(self.page.locator('#categoryList')).not_to_contain_text('Holiday <test>')

    def test_custom_category_can_be_renamed_from_category_menu(self):
        self.page.set_viewport_size({'width':390,'height':844})
        self.page.locator('nav [data-view="categories"]').click()
        self.page.locator('#newCategoryName').fill('Omdøb mig')
        self.page.get_by_role('button',name='Tilføj kategori',exact=True).click()
        rename=self.page.get_by_role('button',name='Omdøb Omdøb mig',exact=True)
        expect(rename).to_be_visible()
        rename.click()
        expect(self.page.locator('#categoryRenameDialog')).to_be_visible()
        expect(self.page.locator('#categoryRenameInput')).to_have_value('Omdøb mig')
        self.page.locator('#categoryRenameInput').fill('Nyt kategorinavn')
        self.page.locator('#saveCategoryRename').click()
        expect(self.page.locator('#categoryRenameDialog')).not_to_be_visible()
        expect(self.page.locator('#categoryList')).to_contain_text('Nyt kategorinavn')
        expect(self.page.locator('#categoryList')).not_to_contain_text('Omdøb mig')
        expect(self.page.get_by_role('button',name='Omdøb Nyt kategorinavn',exact=True)).to_be_visible()
        self.page.reload()
        self.page.locator('nav [data-view="categories"]').click()
        expect(self.page.locator('#categoryList')).to_contain_text('Nyt kategorinavn')
        expect(self.page.get_by_role('button',name='Omdøb Andet',exact=True)).to_have_count(0)

    def test_api_handles_html_gateway_error(self):
        self.page.route('**/api/bank/connect', lambda route: route.fulfill(
            status=502, content_type='text/html', body='<!DOCTYPE html><h1>Bad gateway</h1>'))
        message=self.page.evaluate("""async () => {
            try { await api('/api/bank/connect', {method:'POST',body:'{}'}); }
            catch (error) { return error.message; }
        }""")
        self.assertIn('HTTP 502',message)
        self.assertNotIn('Unexpected token',message)

    def test_custom_account_name_survives_reload_and_updates_filter(self):
        self.page.locator('[data-rename="demo-daily"]').click()
        self.page.locator('#accountNameInput').fill('Food <test>')
        self.page.locator('#saveAccountName').click()
        expect(self.page.locator('#accountNameDialog')).not_to_be_visible()
        self.page.reload()
        expect(self.page.locator('[data-account="demo-daily"]')).to_contain_text('Food <test>')
        expect(self.page.locator('#accountFilter option[value="demo-daily"]')).to_have_text('Food <test>')
        self.page.locator('[data-account="demo-daily"]').click()
        expect(self.page.locator('#accountFilter')).to_have_value('demo-daily')
        self.page.locator('[data-view="accounts"]').click()
        self.page.locator('[data-rename="demo-daily"]').click()
        self.page.locator('#accountNameInput').fill('')
        self.page.locator('#saveAccountName').click()
        expect(self.page.locator('#accountNameDialog')).not_to_be_visible()

    def test_account_navigation_search_and_category_edit(self):
        # A completed demo month always contains Netto, including early in a month.
        month=self.app.test_client().get('/api/dashboard?source=demo').json['months'][1]
        self.page.locator('#month').fill(month)
        self.page.locator('#month').dispatch_event('change')
        self.page.locator('[data-account="demo-daily"]').click()
        expect(self.page.locator('#accountFilter')).to_have_value('demo-daily')
        self.page.locator('#search').fill('Netto')
        expect(self.page.locator('#transactionRows')).to_contain_text('Netto')
        for text in self.page.locator('.merchant-kind').all_text_contents():
            self.assertIn(' \u00b7 ',text)
            self.assertNotIn('?',text)
        expect(self.page.locator('#transactionRows')).not_to_contain_text('Spotify')
        self.assertEqual(self.page.evaluate("transactionState({amount:-6792,category:'Andet',merchant:null,requires_merchant:1}).className"),'transaction-partial')
        self.assertEqual(self.page.evaluate("transactionState({amount:-6792,category:'',merchant:null,requires_merchant:1}).className"),'transaction-incomplete')
        self.assertEqual(self.page.evaluate("transactionState({amount:-6792,category:'Andet',merchant:'McDonald\\'s',requires_merchant:1}).className"),'transaction-complete')
        self.assertEqual(self.page.evaluate("transactionState({amount:-6792,category:'Overførsler',merchant:null,requires_merchant:0}).className"),'transaction-complete')
        merchant_control=self.page.locator('#transactionRows .merchant-picker-button').first
        expect(merchant_control).to_be_visible()
        category=self.page.locator('#transactionRows .category-picker-button').first
        category.click()
        expect(self.page.locator('#categoryDialog')).to_be_visible()
        self.page.locator('#categorySearch').fill('Fri')
        expect(self.page.locator('#categoryOptions .choice-option')).to_have_count(1)
        self.page.locator('#categoryOptions .choice-option').click()
        expect(self.page.locator('#categorySearch')).to_have_value('Fritid')
        self.page.locator('#savePickedCategory').click()
        expect(self.page.locator('#toast')).to_contain_text('Huskes fremover.')

        self.page.locator('#transactionRows [data-edit-merchant]').first.click()
        expect(self.page.locator('#merchantDialog')).to_be_visible()
        self.page.locator('#merchantName').fill('Matas')
        expect(self.page.locator('#merchantOptions .choice-option')).to_have_count(1)
        self.page.locator('#merchantOptions .choice-option').click()
        expect(self.page.locator('#merchantName')).to_have_value('Matas')
        self.page.keyboard.press('Escape')

        self.page.reload()
        self.page.locator('#month').fill(month)
        self.page.locator('#month').dispatch_event('change')
        self.page.locator('.nav-item[data-view="transactions"]').click()
        self.page.locator('#search').fill('Netto')
        expect(self.page.locator('#transactionRows .category-picker-button').first).to_contain_text('Fritid')

    def test_merchant_picker_follows_category_requirement_and_category_is_first(self):
        month=self.app.test_client().get('/api/dashboard?source=demo').json['months'][1]
        self.page.locator('#month').fill(month)
        self.page.locator('#month').dispatch_event('change')
        self.page.locator('.nav-item[data-view="transactions"]').click()
        self.page.locator('#search').fill('Til budgetkonto')
        row=self.page.locator('#transactionRows tr').first
        expect(row).to_be_visible()
        expect(row.locator('.category-picker-button')).to_contain_text('Overførsler')
        expect(row.locator('.merchant-picker-button')).to_have_count(0)
        self.assertEqual(row.locator('td:nth-child(3)').evaluate("el=>el.cellIndex"),2)
        self.assertEqual(row.locator('td:nth-child(4)').evaluate("el=>el.cellIndex"),3)

        row.locator('.category-picker-button').click()
        self.page.locator('#categorySearch').fill('Fritid')
        self.page.locator('#categoryOptions .choice-option').click()
        self.page.locator('#savePickedCategory').click()
        expect(self.page.locator('#categoryDialog')).not_to_be_visible()
        row=self.page.locator('#transactionRows tr').first
        expect(row.locator('.category-picker-button')).to_contain_text('Fritid')
        expect(row.locator('.merchant-picker-button')).to_be_visible()

        row.locator('.category-picker-button').click()
        self.page.locator('#categorySearch').fill('Overførsler')
        self.page.locator('#categoryOptions .choice-option').click()
        self.page.locator('#savePickedCategory').click()
        row=self.page.locator('#transactionRows tr').first
        expect(row.locator('.category-picker-button')).to_contain_text('Overførsler')
        expect(row.locator('.merchant-picker-button')).to_have_count(0)

    def test_category_can_be_created_directly_from_transaction_picker(self):
        month=self.app.test_client().get('/api/dashboard?source=demo').json['months'][1]
        self.page.locator('#month').fill(month)
        self.page.locator('#month').dispatch_event('change')
        self.page.locator('.nav-item[data-view="transactions"]').click()
        self.page.locator('#search').fill('Netto')
        row=self.page.locator('#transactionRows tr').first
        row.locator('.category-picker-button').click()
        expect(self.page.locator('#categoryDialog')).to_be_visible()
        self.page.locator('#categorySearch').fill('Børn test')
        create=self.page.locator('[data-create-category="Børn test"]')
        expect(create).to_be_visible()
        create.click()
        expect(self.page.locator('#categorySearch')).to_have_value('Børn test')
        expect(self.page.locator('#categoryOptions .choice-option.selected')).to_have_text('Børn test')
        expect(self.page.locator('#categoryFilter option')).to_contain_text(['Børn test'])
        self.page.locator('#savePickedCategory').click()
        expect(self.page.locator('#categoryDialog')).not_to_be_visible()
        expect(self.page.locator('#toast')).to_contain_text('Kategori gemt')
        expect(self.page.locator('#categoryMerchantDialog')).to_be_visible()
        expect(self.page.locator('#categoryMerchantContext')).to_contain_text('Børn test')
        self.page.locator('#categoryMerchantForm button[value="yes"]').click()
        expect(self.page.locator('#categoryMerchantDialog')).not_to_be_visible()
        self.page.reload()
        expect(self.page.locator('#appContent')).to_be_visible()
        self.page.locator('#month').fill(month)
        self.page.locator('#month').dispatch_event('change')
        self.page.locator('.nav-item[data-view="transactions"]').click()
        self.page.locator('#search').fill('Netto')
        expect(self.page.locator('#transactionRows .category-picker-button').first).to_contain_text('Børn test')
        categories=self.app.test_client().get('/api/categories').json['items']
        created=next(item for item in categories if item['name']=='Børn test')
        self.assertEqual(created['requires_merchant'],1)

    def test_new_category_can_be_saved_without_merchant(self):
        self.page.locator('.nav-item[data-view="transactions"]').click()
        category_button=self.page.locator('#transactionRows [data-edit-category]').first
        expect(category_button).to_be_visible()
        tid=category_button.get_attribute('data-edit-category')
        category_button.click()
        self.page.locator('#categorySearch').fill('Uden forhandler test')
        self.page.locator('[data-create-category="Uden forhandler test"]').click()
        expect(self.page.locator('#categoryOptions .choice-option.selected')).to_have_text('Uden forhandler test')
        expect(self.page.locator('#categoryMerchantDialog')).not_to_be_visible()
        self.page.locator('#savePickedCategory').click()
        expect(self.page.locator('#categoryMerchantDialog')).to_be_visible()
        self.page.locator('#categoryMerchantForm button[value="no"]').click()
        expect(self.page.locator('#categoryMerchantDialog')).not_to_be_visible()
        category=self.page.locator(f'#transactionRows [data-edit-category="{tid}"]')
        expect(category).to_contain_text('Uden forhandler test')
        expect(self.page.locator(f'#transactionRows [data-edit-merchant="{tid}"]')).to_have_count(0)
        created=next(item for item in self.app.test_client().get('/api/categories').json['items'] if item['name']=='Uden forhandler test')
        self.assertEqual(created['requires_merchant'],0)
        category.click()
        self.page.locator('#savePickedCategory').click()
        expect(self.page.locator('#categoryDialog')).not_to_be_visible()
        expect(self.page.locator('#categoryMerchantDialog')).not_to_be_visible()

    def test_merchant_library_lists_and_deletes_saved_bank_texts_and_merchants(self):
        month=self.app.test_client().get('/api/dashboard?source=demo').json['months'][1]
        self.page.locator('#month').fill(month)
        self.page.locator('#month').dispatch_event('change')
        self.page.locator('.nav-item[data-view="transactions"]').click()
        self.page.locator('#search').fill('Netto')
        row=self.page.locator('#transactionRows tr').first
        row.locator('.merchant-picker-button').click()
        self.page.locator('#merchantName').fill('UI Merchant')
        fixed_on_create=self.page.get_by_label('Opret som fast udgift – forhandleren må ikke bruges i forslag til besparelser')
        expect(fixed_on_create).to_be_visible()
        fixed_on_create.check()
        self.page.locator('#saveMerchant').click()
        expect(self.page.locator('#merchantDialog')).not_to_be_visible()

        self.page.get_by_role('button',name='Forhandlere',exact=True).click()
        expect(self.page.locator('[data-section="merchants"]')).to_be_visible()
        card=self.page.locator('[data-library-merchant="UI Merchant"]')
        expect(card).to_be_visible()
        expect(card).to_contain_text('Fast udgift')
        fixed_toggle=card.locator('[data-merchant-fixed="UI Merchant"]')
        expect(fixed_toggle).to_be_checked()
        fixed_toggle.uncheck()
        card=self.page.locator('[data-library-merchant="UI Merchant"]')
        expect(card.locator('[data-merchant-fixed="UI Merchant"]')).not_to_be_checked()
        expect(card).not_to_contain_text(' · Fast udgift')
        expect(card.locator('[data-delete-merchant-rule]')).to_have_count(1)

        expect(card.locator('[data-delete-merchant-rule]')).to_be_hidden()
        card.locator('details.merchant-rules summary').click()
        expect(card.locator('[data-delete-merchant-rule]')).to_be_visible()
        card.locator('[data-delete-merchant-rule]').click()
        expect(self.page.locator('#merchantDeleteDialog')).to_be_visible()
        expect(self.page.locator('#merchantDeleteText')).to_contain_text('beholder deres forhandler')
        self.page.locator('#confirmMerchantDelete').click()
        expect(self.page.locator('#merchantDeleteDialog')).not_to_be_visible()
        card=self.page.locator('[data-library-merchant="UI Merchant"]')
        expect(card).to_be_visible()
        expect(card.locator('[data-delete-merchant-rule]')).to_have_count(0)

        card.locator('[data-delete-library-merchant]').click()
        expect(self.page.locator('#merchantDeleteText')).to_contain_text('fjernes også fra eksisterende posteringer')
        self.page.locator('#confirmMerchantDelete').click()
        expect(self.page.locator('[data-library-merchant="UI Merchant"]')).to_have_count(0)

    def test_budget_saved_after_reload_and_live_data_empty(self):
        self.page.locator('.edit-budget').first.click()
        self.page.get_by_label('Budget for Mad & indkøb').fill('4567.89')
        self.page.get_by_role('button',name='Gem budget',exact=True).click()
        expect(self.page.locator('#budgetDialog')).not_to_be_visible()
        self.page.reload()
        self.page.locator('.edit-budget').first.click()
        expect(self.page.get_by_label('Budget for Mad & indkøb')).to_have_value('4567.89')
        self.page.get_by_role('button',name='Annuller',exact=True).click()
        self.page.locator('[data-source="live"]').click()
        expect(self.page.locator('#accounts')).to_contain_text('Din første konto starter her')
        expect(self.page.locator('#transactionRows tr')).to_have_count(0)
        self.page.locator('[data-connect]').first.click()
        expect(self.page.locator('#bankSetup')).to_be_visible()
        expect(self.page.locator('.permission-box')).to_contain_text('kan ikke betale')

    def test_incomplete_dialog_keeps_all_columns_visible_with_long_accounts(self):
        db_path=self.app.extensions['db_path']
        with connect(db_path) as db:
            old_name=db.execute("SELECT custom_name FROM accounts WHERE id='demo-daily'").fetchone()[0]
            db.execute("UPDATE accounts SET custom_name='Opsparing til køb af bolig med et meget langt kontonavn' WHERE id='demo-daily'")
            db.execute('''INSERT INTO transactions(account_id,external_id,booked_on,description,amount,currency,category)
                          VALUES ('demo-daily','modal-width',?,'MCD 05758 SP FOLKEHUSET ABSALON med en lang banktekst',-123456789,'DKK','Andet')''',
                       (date.today().isoformat(),))
        try:
            self.page.reload()
            self.page.locator('#incompleteTransactionsCard').click()
            dialog=self.page.locator('#incompleteTransactionsDialog')
            row=self.page.locator('#incompleteTransactionRows tr').filter(has_text='MCD 05758 SP FOLKEHUSET ABSALON')
            expect(row).to_be_visible()
            for width in (1110,1440,800,390):
                self.page.set_viewport_size({'width':width,'height':1000})
                self.assertTrue(dialog.evaluate('e=>e.scrollWidth<=e.clientWidth+1'))
                self.assertTrue(dialog.locator('.table-scroll').evaluate('e=>e.scrollWidth<=e.clientWidth+1'))
                for selector in ('.amount-cell','.category-picker-button','.merchant-picker-button'):
                    element=row.locator(selector)
                    expect(element).to_be_visible()
                    self.assertTrue(element.evaluate('e=>{const r=e.getBoundingClientRect(),d=e.closest("dialog").getBoundingClientRect();return r.left>=d.left&&r.right<=d.right}'))
                    self.assertTrue(element.evaluate('e=>e.scrollWidth<=e.clientWidth+1'))
                folder=Path(__file__).resolve().parents[1]/'test-results'
                folder.mkdir(exist_ok=True)
                self.page.screenshot(path=str(folder/f'incomplete-dialog-{width}.png'))
        finally:
            with connect(db_path) as db:
                db.execute("UPDATE accounts SET custom_name=? WHERE id='demo-daily'",(old_name,))
                db.execute("DELETE FROM transactions WHERE external_id='modal-width'")

    def test_overview_uses_incomplete_card_and_transactions_live_in_menu(self):
        with connect(self.app.extensions['db_path']) as db:
            db.execute("""INSERT INTO transactions(account_id,external_id,booked_on,description,amount,currency,category)
                          VALUES ('demo-daily','overview-missing',?,'Overview missing test',-1234,'DKK','Andet')""",
                       (date.today().isoformat(),))
        self.page.reload()
        expect(self.page.locator('#appContent')).to_be_visible()
        expect(self.page.locator('[data-section="transactions"]')).not_to_be_visible()
        card=self.page.locator('#incompleteTransactionsCard')
        expect(card).to_be_visible()
        before=int(self.page.locator('#incompleteTransactionsCount').inner_text())
        self.assertGreaterEqual(before,1)

        card.click()
        expect(self.page.locator('#incompleteTransactionsDialog')).to_be_visible()
        modal_row=self.page.locator('#incompleteTransactionRows tr').filter(has_text='Overview missing test')
        expect(modal_row).to_be_visible()
        modal_row.locator('.merchant-picker-button').click()
        expect(self.page.locator('#merchantDialog')).to_be_visible()
        self.page.locator('#merchantName').fill('Overview Merchant')
        self.page.locator('#saveMerchant').click()
        expect(self.page.locator('#merchantDialog')).not_to_be_visible()
        expect(self.page.locator('#incompleteTransactionRows tr').filter(has_text='Overview missing test')).to_have_count(0)
        expect(self.page.locator('#incompleteTransactionsCount')).to_have_text(str(before-1))

        self.page.locator('#viewAllTransactions').click()
        expect(self.page.locator('#incompleteTransactionsDialog')).not_to_be_visible()
        expect(self.page.locator('[data-section="transactions"]')).to_be_visible()
        expect(self.page.locator('#transactionRows')).to_contain_text('Overview missing test')

    def test_last_month_review_two_pages_and_currency_reset(self):
        from datetime import timedelta
        db_path=self.app.extensions['db_path']
        previous=(date.today().replace(day=1)-timedelta(days=1)).strftime('%Y-%m')
        with connect(db_path) as db:
            for index in range(12):
                db.execute('''INSERT INTO transactions(account_id,external_id,booked_on,description,
                              amount,currency,category,merchant)
                              VALUES ('demo-daily',?,?,'Review page',?,'DKK','Fritid',?)''',
                           (f'review-page-{index}',previous+'-12',-(2000000-index*10000),f'Review Page {index:02d}'))
        try:
            self.page.reload()
            review=self.page.locator('.spending-review-panel')
            rows=self.page.locator('#lastMonthReviewList li')
            expect(rows).to_have_count(5)
            expect(rows.first).to_contain_text('Review Page 00')
            expect(self.page.locator('#lastMonthReviewPrevious')).to_be_disabled()
            expect(self.page.locator('#lastMonthReviewRange')).to_have_text('Viser 1–5 af 10')
            self.page.locator('#lastMonthReviewNext').click()
            expect(rows).to_have_count(5)
            expect(rows.first).to_contain_text('Review Page 05')
            expect(rows.last).to_contain_text('Review Page 09')
            expect(self.page.locator('#lastMonthReviewPage')).to_have_text('Side 2 af 2')
            expect(self.page.locator('#lastMonthReviewNext')).to_be_disabled()
            for width in (390,1440):
                self.page.set_viewport_size({'width':width,'height':1050})
                self.assertTrue(review.evaluate('e=>e.scrollWidth<=e.clientWidth+1'))
                folder=Path(__file__).resolve().parents[1]/'test-results'
                folder.mkdir(exist_ok=True)
                review.screenshot(path=str(folder/f'last-month-review-page2-{width}.png'))
            self.page.locator('#lastMonthReviewPrevious').click()
            expect(rows.first).to_contain_text('Review Page 00')
            self.page.locator('#lastMonthReviewNext').click()
            self.page.locator('#currency').select_option('EUR')
            expect(self.page.locator('#lastMonthReviewPagination')).to_be_hidden()
            expect(rows).to_have_count(0)
            self.page.locator('#currency').select_option('DKK')
            expect(rows.first).to_contain_text('Review Page 00')
            expect(self.page.locator('#lastMonthReviewPage')).to_have_text('Side 1 af 2')
        finally:
            with connect(db_path) as db:
                db.execute("DELETE FROM transactions WHERE external_id LIKE 'review-page-%'")

    def test_last_month_merchant_review_is_separate_from_savings_and_mobile_friendly(self):
        self.page.set_viewport_size({'width':390,'height':844})
        review = self.page.locator('.spending-review-panel')
        expect(review).to_be_visible()
        expect(review.locator('#lastMonthReviewTitle')).to_contain_text('Forbrug, der er værd at kigge på')
        expect(self.page.locator('#lastMonthReviewList li')).to_have_count(5)
        expected_month = self.page.evaluate("""() => {
            const now=new Date(), prior=new Date(now.getFullYear(),now.getMonth()-1,15);
            return monthName(prior.getFullYear()+'-'+String(prior.getMonth()+1).padStart(2,'0'));
        }""")
        expect(self.page.locator('#lastMonthReviewPeriod')).to_contain_text(expected_month)
        original = self.page.locator('#lastMonthReviewList').inner_text()
        # The dashboard insight always covers the last finished month,
        # regardless of which calendar month is currently selected.
        self.page.locator('#month').fill('2024-01')
        self.page.locator('#month').dispatch_event('change')
        expect(self.page.locator('#lastMonthReviewPeriod')).to_contain_text(expected_month)
        self.assertEqual(self.page.locator('#lastMonthReviewList').inner_text(), original)
        self.assertLessEqual(self.page.evaluate('document.documentElement.scrollWidth'),390)
        self.page.get_by_role('button',name='Opsparingsmål',exact=True).click()
        expect(review).not_to_be_visible()

    def test_mobile_layout_dialog_and_navigation(self):
        self.page.set_viewport_size({'width':390,'height':844})
        expect(self.page.locator('#appContent')).to_be_visible()
        self.assertLessEqual(self.page.evaluate('document.documentElement.scrollWidth'),390)
        expect(self.page.locator('.summary-card .metric-icon svg')).to_have_count(3)
        self.assertEqual(self.page.locator('.summary-card .metric-icon').evaluate_all("els=>els.map(el=>el.textContent.trim())"),['','',''])
        self.assertEqual(self.page.locator('.nav-item[data-view="overview"] use').get_attribute('href'),'#icon-grid')
        self.assertEqual(self.page.locator('.nav-item[data-view="categories"] use').get_attribute('href'),'#icon-tag')
        self.page.locator('.nav-item[data-view="budget"]').click()
        expect(self.page.locator('.full-budget')).to_be_visible()
        self.page.locator('.full-budget .edit-budget').click()
        expect(self.page.get_by_role('button',name='Gem budget',exact=True)).to_be_visible()
        self.assertLessEqual(self.page.locator('#budgetDialog').bounding_box()['width'],390)
        self.page.keyboard.press('Escape')
        self.page.locator('.nav-item[data-view="transactions"]').click()
        expect(self.page.locator('[data-section="transactions"]')).to_be_visible()
        self.assertLessEqual(self.page.evaluate('document.documentElement.scrollWidth'),390)
        self.assertEqual(self.page.locator('#search').evaluate("el=>getComputedStyle(el).fontSize"),'16px')
        self.assertEqual(self.page.locator('#accountFilter').evaluate("el=>getComputedStyle(el).fontSize"),'16px')
        self.assertEqual(self.page.locator('#categoryFilter').evaluate("el=>getComputedStyle(el).fontSize"),'16px')
        self.assertEqual(self.page.locator('#merchantName').evaluate("el=>getComputedStyle(el).fontSize"),'16px')
        amount=self.page.locator('td.amount-cell').first.bounding_box()
        self.assertLessEqual(amount['x']+amount['width'],390)
        colored=self.page.locator('#transactionRows tr.transaction-complete, #transactionRows tr.transaction-partial, #transactionRows tr.transaction-incomplete').first
        expect(colored).to_be_visible()
        self.assertNotEqual(colored.evaluate("el=>getComputedStyle(el).backgroundColor"),'rgba(0, 0, 0, 0)')
        self.assertEqual(colored.locator('td').first.evaluate("el=>getComputedStyle(el).backgroundColor"),'rgba(0, 0, 0, 0)')

    def test_credentials_form_errors_save_and_mobile_layout(self):
        self.page.locator('[data-connect]').first.click()
        self.page.locator('#bankAppId').fill('invalid')
        self.page.locator('#bankPrivateKey').fill('invalid private key')
        self.page.locator('#saveBankCredentials').click()
        expect(self.page.locator('#bankError')).to_contain_text('UUID')
        expect(self.page.locator('#bankPrivateKey')).to_have_value('invalid private key')
        self.page.set_viewport_size({'width':390,'height':844})
        self.assertFalse(self.page.locator('#bankDialog').evaluate('(el)=>el.scrollWidth>el.clientWidth'))
        self.page.route('**/api/bank/credentials', lambda route: route.fulfill(
            content_type='application/json', body='{"ok":true,"provider_configured":true}'))
        self.page.route('**/api/banks', lambda route: route.fulfill(
            content_type='application/json', body='{"banks":[{"name":"Test Bank"}]}'))
        self.page.locator('#saveBankCredentials').click()
        expect(self.page.locator('#bankPicker')).to_be_visible()
        expect(self.page.locator('#bankPrivateKey')).to_have_value('')
        expect(self.page.locator('#bankSelect')).to_have_value('Test Bank')
        self.page.locator('#editBankCredentials').click()
        expect(self.page.locator('#bankSetup')).to_be_visible()
        self.page.locator('#bankPrivateKey').fill('temporary secret')
        self.page.keyboard.press('Escape')
        expect(self.page.locator('#bankPrivateKey')).to_have_value('')

    def test_custom_bank_search_keyboard_and_kreditbanken_available(self):
        self.page.evaluate('config.provider_configured=true')
        self.page.route('**/api/banks',lambda route:route.fulfill(content_type='application/json',
            body='{"banks":[{"name":"Nordea"},{"name":"Kreditbanken"}]}'))
        self.page.locator('[data-connect]').first.click()
        self.page.locator('#bankDropdownButton').click()
        self.page.locator('#bankSearch').fill('kredit')
        expect(self.page.locator('#bankOptions').get_by_role('option')).to_have_count(1)
        self.page.locator('#bankSearch').press('ArrowDown')
        self.page.locator('#bankSearch').press('Enter')
        expect(self.page.locator('#bankSelectedName')).to_have_text('Kreditbanken')
        expect(self.page.locator('#bankSelect')).to_have_value('Kreditbanken')
        expect(self.page.locator('#bankAvailability')).not_to_be_visible()
        expect(self.page.locator('#bankDropdownPanel')).not_to_be_visible()
        self.page.locator('#bankDropdownButton').click()
        self.page.locator('#bankSearch').press('Escape')
        expect(self.page.locator('#bankDialog')).to_be_visible()
        expect(self.page.locator('#bankDropdownPanel')).not_to_be_visible()

    def test_unavailable_kreditbanken_and_empty_search_on_mobile(self):
        self.page.evaluate('config.provider_configured=true')
        self.page.route('**/api/banks',lambda route:route.fulfill(content_type='application/json',
            body='{"banks":[{"name":"Nordea"}]}'))
        self.page.locator('[data-connect]').first.click()
        self.page.set_viewport_size({'width':390,'height':844})
        self.page.locator('#bankDropdownButton').click()
        self.page.locator('#bankSearch').fill('kredit')
        expect(self.page.locator('#bankOptions').get_by_role('option')).to_have_attribute('aria-disabled','true')
        self.page.locator('#bankSearch').press('ArrowDown')
        self.page.locator('#bankSearch').press('Enter')
        expect(self.page.locator('#bankSelect')).to_have_value('Nordea')
        expect(self.page.locator('#bankAvailability')).to_be_visible()
        self.assertFalse(self.page.locator('#bankDialog').evaluate('(el)=>el.scrollWidth>el.clientWidth'))
        self.page.locator('#bankSearch').fill('no such bank')
        expect(self.page.locator('#bankSearchEmpty')).to_be_visible()
        self.page.locator('#bankSearch').fill('nord')
        self.page.locator('#bankOptions').get_by_role('option').click()
        expect(self.page.locator('#bankDropdownPanel')).not_to_be_visible()
        expect(self.page.locator('#bankSelectedName')).to_have_text('Nordea')

    def test_server_error_is_visible_and_reload_recovers(self):
        self.page.route('**/api/dashboard?**',lambda route:route.fulfill(status=500,content_type='application/json',body='{"error":"Testfejl"}'))
        self.page.reload()
        expect(self.page.locator('#loadError')).to_have_text('Testfejl')
        self.page.unroute('**/api/dashboard?**')
        self.page.reload()
        expect(self.page.locator('#appContent')).to_be_visible()
        expect(self.page.locator('#loadError')).not_to_be_visible()

if __name__=='__main__':
    unittest.main()
