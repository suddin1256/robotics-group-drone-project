"""Scripted mission state-machine preview. Proposals only; never flight commands."""

STAGES=[('takeoff_2ft','takeoff_height_reached'),('find_home','home_marker_stable'),
        ('connect_home_to_launch','home_alignment_valid'),('turn_toward_room','turn_away_complete'),
        ('check_forward_path','forward_clearance_validated'),('short_outward_step','outward_step_complete'),
        ('establish_floor','independent_floor_height_valid'),('climb_to_scan_height','scan_height_reached'),
        ('scan_room','scan_complete'),('return_above_launch','return_hover_verified'),('manual_landing','manual_landed')]


class MissionSequence:
    def __init__(self):self.index=0;self.cancelled=False;self.reason='Preview only; no motion authorized'
    def update(self,feedback):
        if feedback.get('manual_override'):
            self.cancelled=True;self.reason='Human takeover; explicit new preview required'
        elif not feedback.get('fresh_status'):
            self.reason='Pause proposal: flight or positioning data missing/stale'
        elif feedback.get('battery_return_requested') and self.index<9:
            if feedback.get('home_alignment_valid'):
                self.index=9;self.reason='Return requested; route and hover still require verification'
            else:self.reason='Home alignment unavailable; manual recovery required'
        elif not self.cancelled and self.index<len(STAGES):
            if feedback.get(STAGES[self.index][1]) is True:
                self.index+=1;self.reason='Preview advanced on supplied confirmation'
            else:self.reason='Waiting for '+STAGES[self.index][1]
        return {'stage':'cancelled' if self.cancelled else STAGES[self.index][0] if self.index<len(STAGES) else 'complete',
                'reason':self.reason,'preview_only':True,'motion_authorized':False,'automatic_landing':False}
