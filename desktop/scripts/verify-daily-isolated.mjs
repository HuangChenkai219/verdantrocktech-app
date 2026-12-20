// Driven only from tests/test_sg_closure.py. The Worker and both stores are disposable.
import assert from 'node:assert/strict';
import {resolve} from 'node:path';

export async function daily(page,phase,out) {
  const button=(parent,name)=>parent.getByRole('button',{name,exact:true});
  const route=async url=>page.goto('http://tauri.localhost/#/'+url);
  const task=page.locator('[data-bca-task]');
  const gate=task.locator('[data-dispatch-gate]');
  const settings=page.getByRole('group',{name:'每日计划'});
  const capture=(area,file)=>area.screenshot({path:resolve(out,file+'.png')});
  const maintenance=page.getByRole('region',{name:'登记资料维护'});
  await task.getByText(/隔离验证/).waitFor();
  if(phase==='configure'){
    await gate.getByText('全局派发未停止').waitFor();
    await route('settings/module/leads');
    await settings.getByText(/自动采集关闭/).waitFor();
    await settings.getByLabel('联合定时采集 ACRA 与 Overture').check();
    await settings.getByLabel('时区').fill('UTC');
    await settings.getByLabel('时段 1').fill('08:01');
    const shard=settings.getByRole('checkbox',{name:'A',exact:true});
    await shard.check();
    await button(settings,'保存并启用自动采集').click();
    await page.getByText('调度设置已保存',{exact:true}).waitFor();
    await settings.getByText(/自动采集已配置启用/).waitFor();
    await capture(settings,'daily-on');
  } else if(phase==='stop'){
    await button(page,'ACRA 批次规划').click();
    const batch=page.getByRole('region',{name:'ACRA 实际批次'});
    await batch.getByText(/已提交 1 . 1 · 共享请求 5/).waitFor();
    await capture(batch,'daily-receipt');
    await route('settings/module/leads');
    await settings.getByText(/自动采集已配置启用/).waitFor();
    assert.equal(await settings.getByLabel('时区').inputValue(),'UTC');
    assert.ok(await settings.getByLabel('联合定时采集 ACRA 与 Overture').isChecked());
    assert.equal(await settings.getByLabel('时段 1').inputValue(),'08:01');
    await button(settings,'关闭自动采集').click();
    await settings.getByText(/自动采集关闭/).waitFor();
    await capture(settings,'daily-off');
    await route('leads/tasks');
    await button(gate,'全局紧急停止').click();
    await gate.getByText('全局急停已生效').waitFor();
    assert.ok(await button(task,'一键采集').isDisabled());
    await capture(task,'emergency-stop');
  } else if(phase==='reopen'){
    await gate.getByText('全局急停已生效').waitFor();
    assert.ok(await button(task,'一键采集').isDisabled());
    await button(gate,'恢复全局派发').click();
    await button(gate,'取消恢复').click();
    assert.ok(await button(task,'一键采集').isDisabled());
    await button(gate,'恢复全局派发').click();
    await button(gate,'确认恢复派发').click();
    await gate.getByText('全局派发未停止').waitFor();
    await button(task,'一键采集').click();
    await task.getByText(/source_rights/).waitFor();
    await capture(task,'reopened-denied-source');
    await route('leads/database');
    const candidates=page.locator('[data-acra-candidates]');
    await candidates.getByLabel('命中 SSIC').fill('23951');
    await button(candidates,'筛选候选').click();
    await candidates.locator('tbody tr button').first().click();
    await candidates.getByText('复核历史',{exact:true}).waitFor();
    await candidates.getByLabel('复核决定').selectOption('needs_supplement');
    await candidates.getByLabel('决定理由').fill('Isolated review of schedule receipt');
    await button(candidates,'审核并确认').click();
    await button(candidates,'确认提交').click();
    await candidates.locator('ol').getByText(/Isolated review/).waitFor();
    await candidates.getByLabel('复核决定').selectOption('undo');
    await candidates.getByLabel('决定理由').fill('Isolated undo');
    await button(candidates,'审核并确认').click();
    await button(candidates,'确认提交').click();
    await candidates.locator('ol').getByText(/Isolated undo/).waitFor();
    await capture(candidates,'candidate-review');
    await route('settings/module/leads');
    await button(maintenance,'清理到期资料').click();
    await button(maintenance,'取消清理').click();
    await button(maintenance,'清理到期资料').click();
    await button(maintenance,'确认清理到期资料').click();
    await maintenance.getByText(/清理完成 · 候选 0/).waitFor();
  } else {
    await route('settings/module/leads');
    await button(maintenance,'清理到期资料').click();
    await button(maintenance,'确认清理到期资料').click();
    await maintenance.getByText(/清理完成 · 候选 1/).waitFor();
    await capture(maintenance,'retention-cleanup');
    await route('leads/database');
    await page.getByText('暂无可见隔离候选',{exact:true}).waitFor();
  }
  console.log('Tauri daily phase verified',phase);
}
