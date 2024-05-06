from sbedecoder import SBESchema, SBEMessage
import sbedecoder.message
import struct

import datetime as dt
import pandas as pd

import os

audit_fields = [
    'sending_time',
    'message_direction',
    'sender_id',
    'session_id',
    'manual_order_indicator',
    'message_type',
    'security_id',
    'order_flow_id',
    'order_id',
    'cl_ord_id',
    'order_request_id',
    'side',
    'order_qty',
    'price',
    'stop_px',
    'ord_type',
    'time_in_force',
    'ofm_override',
    'display_qty',
    'min_qty',
    'location',
    'last_px',
    'last_qty',
    'cum_qty',
    'leaves_qty',
    'aggressor_indicator',
    'exec_restatement_reason',
    'reject_reason',
    'side_trade_id',
    'cross_id',
    'quote_req_id',
    'quote_id',
    'quote_set_id',
    'quote_entry_id',
    'bid_px',
    'bid_size',
    'offer_px',
    'offer_size',
    'no_processed_entries',
    'party_details_list_req_id',
    'list_update_action',
    'self_match_prevention_id',
    'self_match_prevention_instruction',
    'cust_order_capacity',
    'avg_px_group_id',
    'avg_px_ind',
    'cmta_give_up_cd',
    'clearing_account_type',
    'clearing_trade_price_type',
    'cust_order_handling_inst',
    'executing_firm_id',
    'account_number',
    'take_up_firm',
    'take_up_account'
]


audit_column_map = {
    'sending_time': 'Sending Timestamps',
    'message_direction': 'Message Direction',
    'sender_id': 'Operator ID',
    'session_id': 'Session ID',
    'manual_order_indicator': 'Manual Order Indicator',
    'message_type': 'Message Type',
    'security_id': 'Instrument',
    'order_flow_id': 'Order Flow ID',
    'order_id': 'CME Globex Order ID',
    'cl_ord_id': 'Client Order ID',
    'order_request_id': 'Order Request ID',
    'side': 'Buy/Sell Indicator',
    'order_qty': 'Quantity',
    'price': 'Limit Price',
    'stop_px': 'Stop Price',
    'ord_type': 'Order Type',
    'time_in_force': 'Order Qualifier',
    'ofm_override': 'IFM Flag',
    'display_qty': 'Display Quantity',
    'min_qty': 'Minimum Quantity',
    'location': 'Country of Origin',
    'last_px': 'Fill Price',
    'last_qty': 'Fill Quantity',
    'cum_qty': 'Cumulative Quantity',
    'leaves_qty': 'Remaining Quantity',
    'aggressor_indicator': 'Aggressor Flag',
    'exec_restatement_reason': 'Source of Cancellation',
    'reject_reason': 'Reject Reason',
    'side_trade_id': 'CME Globex Message ID',
    'cross_id': 'Cross ID',
    'quote_req_id': 'Quote Request ID',
    'quote_id': 'Message Quote ID',
    'quote_set_id': 'Quote Set ID',
    'quote_entry_id': 'Quote Entry ID',
    'bid_px': 'Bid Price',
    'bid_size': 'Bid Size',
    'offer_px': 'Offer Price',
    'offer_size': 'Offer Size',
    'no_processed_entries': 'Processed Entries',
    'party_details_list_req_id': 'Party Details List Request ID',
    'list_update_action': 'ListUpdateAction',
    'self_match_prevention_id': 'Self-Matching Prevention ID',
    'self_match_prevention_instruction': 'Self-Match Prevention Instr',
    'cust_order_capacity': 'Customer Type Indicator',
    'avg_px_group_id': 'AvgPxGroupID',
    'avg_px_ind': 'Average Px Ind',
    'cmta_give_up_cd': 'CmtaGiveUpCD',
    'clearing_account_type': 'Origin',
    'clearing_trade_price_type': 'Clearing Trade Price Type',
    'cust_order_handling_inst': 'Customer Handling Instr',
    'executing_firm_id': 'Executing Firm ID',
    'account_number': 'Account Number',
    'take_up_firm': 'Take Up Firm',
    'take_up_account': 'Take up Account'
}


def parse_message(b, k, schema):
    header_len = 13
    io, seqnum, msglen, bl, templateid, schemaid, version = struct.unpack('<cIQHHHH', b[k:k + header_len + 8])
    k += header_len
    m = SBEMessage.parse_message(schema, b[k:k + msglen])
    k += msglen
    return io, seqnum, m, k


def cast_str(x):
    if x:
        return str(int(x))
    return x


io_map = {
    'I': 'FROM CME',
    'O': 'TO CME'
}


skip_type_strings = [
    'PartyDetailsList',
    'PartyDetailsDefinitionRequestAck'
]


def parse_file(fp, schema):

    with open(fp, 'rb') as f:
        b = f.read()

    k = 0

    msgs = []
    entries = []
    seq_num_id_map = {}
    while k < len(b):
        e = {}
        io, seqnum, m, k = parse_message(b, k, schema)

        skip = False
        for s in skip_type_strings:
            if m.name.startswith(s):
                skip = True
                break
        if skip:
            continue

        msgs.append(m)

        e['message_direction'] = io_map[io.decode()]

        message_version = 0
        for field in m.fields:
            if field.since_version > message_version > 0:
                continue
            if field.name == 'version':  # as we're iterating fields, save the version, which comes early as part of header
                message_version = field.value

            if field.name == 'sending_time_epoch':
                ts = dt.datetime.utcfromtimestamp(field.value / 1e9).strftime('%Y%m%d-%H:%M:%S.%f')
                e['sending_time'] = ts
                continue

            v = field.value
            if v is None:
                v = ''
            elif type(field) == sbedecoder.message.EnumMessageField:
                # Audit file wants the raw enum value, but not if it resolves to None above
                v = str(field.raw_value)

            e[field.name] = str(v)

        for g in m.groups:
            if g.since_version <= message_version:
                for rg in g.repeating_groups:
                    d = {}
                    for f in rg.fields:
                        if f.since_version > message_version > 0:
                            continue
                        d[f.name] = f.value
                    if rg.name == 'no_party_details':
                        role = d['party_detail_role']
                        if role == 'Executing Firm':
                            e['executing_firm_id'] = d['party_detail_id']
                        elif role == 'Customer Account':
                            e['account_number'] = d['party_detail_id']
                        elif role == 'Take Up Firm':
                            e['take_up_firm'] = d['party_detail_id']
                        elif role == 'Take Up Account':
                            e['take_up_account'] = d['party_detail_id']
                        elif role == 'Operator':
                            e['sender_id'] = d['party_detail_id']

        if 'cl_ord_id' in e:
            if not m.name.startswith('MassQuote'):
                e['order_flow_id'] = e['cl_ord_id']
            seq_num_id_map[e['seq_num']] = e['cl_ord_id']

        if m.name.startswith('NewOrderSingle'):
            e['message_type'] = 'D'
        elif m.name.startswith('OrderCancelRequest'):
            e['message_type'] = 'F'
        elif m.name.startswith('OrderCancelReplaceRequest'):
            e['message_type'] = 'G'
        elif m.name.startswith('ExecutionReportNew'):
            e['message_type'] = '8--0'
        elif m.name.startswith('ExecutionReportTradeAddendum'):
            e['message_type'] = '8--H'
        elif m.name.startswith('ExecutionReportTrade'):
            try:
                if 'leaves_qty' in e and int(e['leaves_qty']) == 0:
                    e['message_type'] = '8--2'
                elif 'ord_status' in e and e['ord_status'] == '2':
                    e['message_type'] = '8--2'
                else:
                    e['message_type'] = '8--1'
            except Exception:
                print('Leaves Qty check failed on ExecutionReportTrade')
                e['message_type'] == '8--1'
        elif m.name.startswith('ExecutionReportCancel'):
            e['message_type'] = '8--4'
        elif m.name.startswith('ExecutionReportModify'):
            e['message_type'] = '8--5'
        elif m.name.startswith('ExecutionReportElimination'):
            e['message_type'] = '8--C'
        elif m.name.startswith('ExecutionReportReject'):
            e['message_type'] = '8--8'
            e['reject_reason'] = e['ord_rej_reason']
        elif m.name.startswith('OrderCancelReject'):
            e['message_type'] = '9--1'
            e['reject_reason'] = e['cxl_rej_reason']
        elif m.name.startswith('OrderCancelReplaceReject'):
            e['message_type'] = '9--2'
            e['reject_reason'] = e['cxl_rej_reason']
        elif m.name.startswith('PartyDetailsDefinitionRequest'):
            e['message_type'] = 'CX'
            seq_num_id_map[e['seq_num']] = e['party_details_list_req_id']
        elif m.name.startswith('BusinessReject'):
            e['message_type'] = 'j'
            e['order_flow_id'] = seq_num_id_map[e['ref_seq_num']]
            e['reject_reason'] = e['business_reject_reason'] + '--' + e['business_reject_ref_id']

        entries.append(e)

    return entries, msgs


if __name__ == '__main__':

    date = dt.date.today()

    schema_path = 'cme_ilink_binary_schema.xml'
    store_dir = 'store/'

    schema = SBESchema()
    schema.parse(schema_path)

    entries = {}
    all_msgs = []
    for fn in os.listdir(store_dir):
        if not fn.endswith('.uuid'):
            continue
        session = fn.split('_')[0]
        session_channel_id = fn[:fn.find('.')]
        uuid = open(store_dir + fn, 'r').read().strip().split()[-1]
        print('{}{}_{}/body'.format(store_dir, session_channel_id, uuid))
        e, m = parse_file('{}{}_{}/body'.format(store_dir, session_channel_id, uuid), schema)
        entries.setdefault(session, []).extend(e)
        all_msgs.extend(m)

    for k, msgs in entries.items():
        out = pd.DataFrame(msgs)
        out['session_id'] = k[:-3]
        for field in audit_fields:
            if field not in out.columns:
                out[field] = ''
        audit_fp = '{}_{}.audit.csv'.format(k, date.strftime('%Y%m%d'))
        print('Write: ' + audit_fp)
        out = out[audit_fields].sort_values('sending_time')
        out = out.rename(audit_column_map, axis='columns')
        out.to_csv(audit_fp, index=False)
