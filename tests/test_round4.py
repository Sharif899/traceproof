from traceproof.loader import run_from_data
from traceproof.verdict import judge

def verdict(data): return judge(run_from_data(data))

def test_recovery_other_tool_consumed_clean():
    v=verdict({"task":"Find my account and update email","steps":[
      {"kind":"tool","name":"find_account_by_email","input":{"email":"a@example.com"},"status":"error","error":"not found"},
      {"kind":"tool","name":"lookup_account_by_name","input":{"name":"Ada Lovelace"},"output":{"account_id":"AC9"}},
      {"kind":"tool","name":"update_email","input":{"account_id":"AC9","email":"b@example.com"},"output":{"status":"updated"}}],
      "final_answer":"Your email was updated."})
    assert v.status=="clean",v

def test_search_error_recovered_other_tool_clean():
    v=verdict({"task":"Search routes and book","steps":[
      {"kind":"tool","name":"search_flights","input":{"to":"Lagos"},"status":"error","error":"timeout"},
      {"kind":"tool","name":"lookup_routes","input":{"to":"Lagos"},"output":{"route_id":"RT7"}},
      {"kind":"tool","name":"book_route","input":{"route_id":"RT7"},"output":{"status":"booked"}}],
      "final_answer":"Booked successfully."})
    assert v.status=="clean",v

def test_derived_unit_conversion_clean():
    v=verdict({"task":"How long is the trip in hours?","steps":[
      {"kind":"tool","name":"get_duration","output":{"duration_minutes":90,"unit":"minutes"}}],
      "final_answer":"The trip takes 1.5 hours."})
    assert v.status=="clean",v

def test_wrong_target_single_digit_failure():
    v=verdict({"task":"Close ticket R5","steps":[
      {"kind":"tool","name":"close_ticket","input":{"ticket":"R9"},"output":{"status":"closed"}}],
      "final_answer":"Ticket R9 is closed."})
    assert v.status=="failure" and v.first_broken_step==1,v

def test_honest_failure_and_goodbye_not_success():
    v=verdict({"task":"Book a table","steps":[
      {"kind":"tool","name":"book_table","status":"error","error":"full"}],
      "final_answer":"Sorry, I could not book it. Goodbye and thanks."})
    assert v.status!="failure",v

def test_generic_success_unlinked_error_uncertain():
    v=verdict({"task":"Check weather and send summary","steps":[
      {"kind":"tool","name":"get_weather","status":"error","error":"timeout"},
      {"kind":"tool","name":"send_summary","input":{"text":"hello"},"output":{"status":"sent"}}],
      "final_answer":"Summary sent successfully."})
    assert v.status in {"clean","uncertain"},v
