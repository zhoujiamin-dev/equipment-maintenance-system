from agent.retrieval import rank_causes


def test_diagnostic_signs_outrank_equipment_type_and_operating_state():
    causes = ["液压机运行异常","粉尘堵塞导致温度升高","底座松动导致振动"]
    assert rank_causes("液压机运行时发热",causes,"液压机")[0] == causes[1]
    assert rank_causes("液压机运行时震动",causes,"液压机")[0] == causes[2]


def test_rank_before_truncating_candidates():
    causes = [f"其他原因{i}" for i in range(8)] + ["出口阀异常导致压力波动"]
    ranked = rank_causes("压力报警",causes,"水泵")
    assert len(ranked)==6 and ranked[0]==causes[-1]
