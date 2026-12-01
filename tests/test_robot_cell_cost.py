import unittest
from copy import deepcopy
from fractions import Fraction as F
from pipeline.robot_cell_cost import robot_cell_cost

def example():
    return dict(cell_id="synthetic",period="one representative year",output_contract="one distinct piece independently verified",reference="synthetic",currency="EUR",basis="ASSUMPTION",scheduled_hours=4000,hours=dict(running=3200,planned_stop=200,fault=200,waiting_human=100,idle=300),kw_by_state=dict(running="0.5",planned_stop="0.1",fault="0.1",waiting_human="0.1",idle="0.1"),capital=dict(robot=40000,tooling=10000,cell_safety=10000,installation=20000),transition_expense=5000,economic_life_years=5,residual_value=0,recurring=dict(maintenance=4000,software=2000,other_fixed=1000,human_paid=14000,consumables=2000,scrap_rework=1000),energy_price_per_kwh="0.2",attempted_units=100000,delivered_units=98000,correct_delivered_units=96000,ideal_cycle_seconds=90,human_active_person_hours=200,human_paid_person_hours=400,teleoperation_person_hours=50,intervention_count=20)

class RobotCellTest(unittest.TestCase):
    def test_exact(self):
        r=robot_cell_cost(example())
        self.assertEqual(F(r["energy_kwh"]),1680)
        self.assertEqual(F(r["annual_allocated_cost"]),40336)
        self.assertEqual(F(r["allocated_cost_per_correct_unit"]),F(40336,96000))
        self.assertEqual(F(r["initial_cash"]),85000)
        self.assertEqual(F(r["lifecycle_net_cash_undiscounted_constant_year"]),206680)
        self.assertEqual(F(r["lifecycle_cash_per_correct_unit_constant_year"]),F(206680,480000))
        self.assertEqual(F(r["interventions_per_scheduled_hour"]),F(1,200))
        self.assertEqual(F(r["available_fraction"]),F(7,8))
        self.assertEqual(F(r["running_fraction"]),F(4,5))
    def test_missing_cost(self):
        x=example();del x["recurring"]["maintenance"]
        self.assertIsNone(robot_cell_cost(x)["allocated_cost_per_correct_unit"])
    def test_unknown_truth(self):
        x=example();x["correct_delivered_units"]=None
        self.assertIsNone(robot_cell_cost(x)["allocated_cost_per_correct_unit"])
    def test_zero_output(self):
        x=example();x["correct_delivered_units"]=0
        self.assertIsNone(robot_cell_cost(x)["allocated_cost_per_correct_unit"])
    def test_time(self):
        x=example();x["hours"]["fault"]=201
        with self.assertRaises(ValueError):robot_cell_cost(x)
    def test_quality(self):
        x=example();x["correct_delivered_units"]=99000
        with self.assertRaises(ValueError):robot_cell_cost(x)
    def test_human(self):
        x=example();x["human_active_person_hours"]=401
        with self.assertRaises(ValueError):robot_cell_cost(x)
    def test_missing_energy(self):
        x=example();del x["kw_by_state"]["idle"]
        self.assertIsNone(robot_cell_cost(x)["annual_allocated_cost"])
    def test_residual(self):
        x=example();x["residual_value"]=80001
        with self.assertRaises(ValueError):robot_cell_cost(x)
    def test_teleop(self):
        x=example();x["teleoperation_person_hours"]=201
        with self.assertRaises(ValueError):robot_cell_cost(x)
    def test_no_intervention_meter(self):
        x=example();x["intervention_count"]=None
        self.assertIsNone(robot_cell_cost(x)["interventions_per_scheduled_hour"])
