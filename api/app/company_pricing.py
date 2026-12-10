from dataclasses import replace


def price_result(result, prices):
    if not prices:
        return result
    components = []
    groups = dict(result.cost_breakdown)
    total = result.unit_cost
    for component in result.unit_bom:
        item = prices.get(component.material_code)
        if item:
            if component.unit_price:
                units = component.cost_per_unit_product / component.unit_price
            else:
                units = component.quantity_per_unit
                if component.unit == "m":
                    units *= (component.length_mm or 0) / 1000
                elif component.area_m2 is not None:
                    units *= component.area_m2
            cost = round(units * item.price, 6)
            delta = cost - component.cost_per_unit_product
            groups[component.category] = round(groups.get(component.category, 0) + delta, 6)
            total += delta
            component = replace(component, unit_price=item.price, cost_per_unit_product=cost, description=item.description)
        components.append(component)
    groups["TOTAL"] = round(total,6)
    return replace(result, unit_bom=components, cost_breakdown=groups, unit_cost=groups["TOTAL"])
