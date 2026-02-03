import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from datetime import datetime

# --- 1. CONFIGURATION ---
st.set_page_config(
    page_title="Multi-Platform Master Ledger",
    page_icon="🌍",
    layout="wide",
)

# Custom CSS for metric styling
st.markdown("""
<style>
    div[data-testid="stMetricValue"] {
        font-size: 24px;
        color: #0083B0;
    }
    .big-font {
        font-size: 20px !important;
        font-weight: bold;
    }
</style>
""", unsafe_allow_html=True)

# --- 2. DATA NORMALIZATION ENGINE ---
def normalize_data(df, platform):
    """
    Standardizes disparate exports (Wave, Orange, APS) into a single format:
    [Timestamp, Agent_ID, Amount, Type, Platform, Flow]
    
    Flow: 'DEBT' (Agent owes us money - e.g. bought float) 
          or 'PAYMENT' (Agent paid us back - e.g. sent money via Orange OR Wave)
    """
    df.columns = df.columns.str.strip().str.lower()
    
    std_data = []
    
    # --- LOGIC PER PLATFORM ---
    if platform == 'Wave':
        # Wave Logic: 
        # 1. "Sell Float" or "Cash In" = DEBT (Float going out, Agent owes us)
        # 2. "Cash Out" = PAYMENT (Float coming in, Agent paying us back)
        # 3. "Transfer":
        #    - Negative Amount (Outgoing) = DEBT (We sent float to agent)
        #    - Positive Amount (Incoming) = PAYMENT (Agent sent float back to us)
        
        timestamp_col = next((c for c in df.columns if 'date' in c or 'when' in c), None)
        agent_col = next((c for c in df.columns if 'counterparty' in c or 'recipient' in c or 'sender' in c), None)
        amt_col = next((c for c in df.columns if 'amount' in c), None)
        type_col = next((c for c in df.columns if 'type' in c or 'what' in c), None)
        
        if timestamp_col and agent_col and amt_col:
            for _, row in df.iterrows():
                trans_type = str(row[type_col]).lower()
                
                # Parse Amount carefully to preserve sign for direction check
                raw_amt_str = str(row[amt_col]).replace(',', '').replace(' GMD', '')
                try:
                    raw_val = float(raw_amt_str)
                except (ValueError, TypeError):
                    raw_val = 0.0
                
                amount = abs(raw_val)
                flow = 'OTHER'
                p_label = 'Wave' # Default label
                
                # --- RULE ENGINE FOR WAVE ---
                
                # CASE A: Standard Float Selling (Cash In / Sell Float) -> DEBT
                if 'sell' in trans_type or 'cash in' in trans_type:
                    flow = 'DEBT (Float Sold)'
                    p_label = 'Wave'
                
                # CASE B: Standard Repayment (Cash Out / Buy Float) -> PAYMENT
                elif 'cash out' in trans_type or 'buy' in trans_type:
                    flow = 'PAYMENT'
                    p_label = 'Wave (Repayment)'

                # CASE C: P2P Transfers (Check Direction)
                elif 'transfer' in trans_type:
                    if raw_val < 0:
                        # Negative = Outgoing = DEBT
                        flow = 'DEBT (Float Sold)'
                        p_label = 'Wave'
                    else:
                        # Positive = Incoming = PAYMENT
                        flow = 'PAYMENT'
                        p_label = 'Wave (Repayment)'
                
                if flow != 'OTHER':
                    std_data.append({
                        'Timestamp': pd.to_datetime(row[timestamp_col], dayfirst=True, errors='coerce'),
                        'Agent_ID': str(row[agent_col]).strip().upper(),
                        'Amount': amount,
                        'Platform': p_label, # Uses 'Wave' or 'Wave (Repayment)' to split columns in Pivot
                        'Flow': flow,
                        'Raw_Type': trans_type
                    })

    elif platform in ['Orange Money', 'APS', 'Western Union']:
        # Repayment Logic: Agents send money TO Master.
        timestamp_col = next((c for c in df.columns if 'date' in c or 'time' in c), None)
        sender_col = next((c for c in df.columns if 'sender' in c or 'from' in c or 'agent' in c), None)
        amt_col = next((c for c in df.columns if 'amount' in c or 'credit' in c), None)
        
        if timestamp_col and sender_col and amt_col:
            for _, row in df.iterrows():
                # For Orange/APS, money coming IN is a PAYMENT from the agent
                amount = float(str(row[amt_col]).replace(',', '').replace(' GMD', '')) if row[amt_col] else 0
                
                std_data.append({
                    'Timestamp': pd.to_datetime(row[timestamp_col], dayfirst=True, errors='coerce'),
                    'Agent_ID': str(row[sender_col]).strip().upper(),
                    'Amount': abs(amount),
                    'Platform': platform,
                    'Flow': 'PAYMENT',
                    'Raw_Type': 'Transfer In'
                })

    return pd.DataFrame(std_data)

# --- 3. SIDEBAR UPLOADS ---
with st.sidebar:
    st.title("📂 Data Sources")
    st.info("Upload daily exports below:")
    
    file_wave = st.file_uploader("1. Wave Export (Float Issued & Repayments)", type=['xlsx', 'xls', 'csv'], key="wave")
    file_orange = st.file_uploader("2. Orange Money (Repayments)", type=['xlsx', 'xls', 'csv'], key="om")
    file_aps = st.file_uploader("3. APS / WU (Repayments)", type=['xlsx', 'xls', 'csv'], key="aps")
    
    st.divider()
    st.header("Audit Params")
    high_val_limit = st.slider("High Value Alert (GMD)", 10000, 200000, 50000, step=5000)

# --- 4. MAIN LOGIC ---
st.title("🌍 Master Agent Reconciliation Center")
st.markdown(f"**Date:** {datetime.now().strftime('%Y-%m-%d')} | **Region:** The Gambia")

all_txs = []

# Process Files if uploaded
if file_wave:
    df_wave = pd.read_excel(file_wave) if file_wave.name.endswith('xls') or file_wave.name.endswith('xlsx') else pd.read_csv(file_wave)
    norm_wave = normalize_data(df_wave, 'Wave')
    all_txs.append(norm_wave)
    st.sidebar.success(f"✅ Loaded {len(norm_wave)} Wave Transactions")

if file_orange:
    df_om = pd.read_excel(file_orange) if file_orange.name.endswith('xls') or file_orange.name.endswith('xlsx') else pd.read_csv(file_orange)
    norm_om = normalize_data(df_om, 'Orange Money')
    all_txs.append(norm_om)
    st.sidebar.success(f"✅ Loaded {len(norm_om)} Orange Repayments")

if file_aps:
    df_aps = pd.read_excel(file_aps) if file_aps.name.endswith('xls') or file_aps.name.endswith('xlsx') else pd.read_csv(file_aps)
    norm_aps = normalize_data(df_aps, 'APS')
    all_txs.append(norm_aps)
    st.sidebar.success(f"✅ Loaded {len(norm_aps)} APS Repayments")

# --- 5. DASHBOARD TABS ---
if all_txs:
    # Combine everything
    master_df = pd.concat(all_txs, ignore_index=True)
    
    if not master_df.empty:
        # Create Tabs
        tab1, tab2, tab3, tab4 = st.tabs(["💰 Settlement & Collections", "🏆 Agent Performance", "🛡️ Security Audit", "📜 Transaction Log"])
        
        # --- TAB 1: SETTLEMENT & COLLECTIONS (The "Who owes what?" view) ---
        with tab1:
            st.subheader("Daily Settlement Status")
            st.caption("Positive Net Balance = Agent Owes You Money. Negative = You Owe Agent.")
            
            # Pivot the data
            pivot = master_df.pivot_table(
                index='Agent_ID', 
                columns='Platform', 
                values='Amount', 
                aggfunc='sum', 
                fill_value=0
            )
            
            # Ensure all columns exist (Critical for single-file uploads)
            expected_cols = ['Wave', 'Wave (Repayment)', 'Orange Money', 'APS']
            for col in expected_cols:
                if col not in pivot.columns:
                    pivot[col] = 0.0

            # Net Calculation
            pivot['Total_Float_Taken'] = pivot['Wave']
            # Repaid includes Wave Repayments now (Bi-directional Logic)
            pivot['Total_Repaid'] = pivot['Orange Money'] + pivot['APS'] + pivot['Wave (Repayment)']
            pivot['Net_Balance_To_Pay'] = pivot['Total_Float_Taken'] - pivot['Total_Repaid']
            
            # 1. Top Level Metrics
            total_debt = pivot['Total_Float_Taken'].sum()
            total_repaid = pivot['Total_Repaid'].sum()
            outstanding = pivot['Net_Balance_To_Pay'].sum()
            
            m1, m2, m3 = st.columns(3)
            m1.metric("Total Float Issued", f"{total_debt:,.0f} GMD")
            m2.metric("Total Repaid (All Channels)", f"{total_repaid:,.0f} GMD")
            m3.metric("Outstanding to Collect", f"{outstanding:,.0f} GMD", delta_color="inverse")
            
            st.divider()

            # 2. The Collections Table
            def color_net(val):
                if val > 100: return 'color: red; font-weight: bold'
                elif val < -100: return 'color: blue; font-weight: bold'
                else: return 'color: green'

            st.dataframe(
                pivot[['Total_Float_Taken', 'Wave (Repayment)', 'Orange Money', 'APS', 'Total_Repaid', 'Net_Balance_To_Pay']]
                .sort_values('Net_Balance_To_Pay', ascending=False)
                .style.format("{:,.0f}")
                .applymap(color_net, subset=['Net_Balance_To_Pay']),
                use_container_width=True,
                height=500
            )
            
            # 3. Downloadable Collections List
            debtors = pivot[pivot['Net_Balance_To_Pay'] > 100].reset_index()
            if not debtors.empty:
                st.warning(f"⚠️ {len(debtors)} Agents have outstanding balances.")
                csv = debtors[['Agent_ID', 'Net_Balance_To_Pay']].to_csv(index=False).encode('utf-8')
                st.download_button(
                    "Download Runner Collections List",
                    csv,
                    "collections_list.csv",
                    "text/csv",
                    key='download-csv'
                )

        # --- TAB 2: AGENT PERFORMANCE (The "Who is working hard?" view) ---
        with tab2:
            st.subheader("Sub-Agent Performance Analysis")
            
            # Filter for just the Float Sales (Business Volume)
            sales_df = master_df[master_df['Flow'].str.contains('DEBT')]
            
            if not sales_df.empty:
                perf_stats = sales_df.groupby('Agent_ID').agg(
                    Total_Volume=('Amount', 'sum'),
                    Tx_Count=('Amount', 'count'),
                    Avg_Tx_Size=('Amount', 'mean')
                ).reset_index().sort_values('Total_Volume', ascending=False)

                col_perf1, col_perf2 = st.columns([2, 1])
                
                with col_perf1:
                    st.markdown("##### Top Agents by Volume (Float Purchased)")
                    fig_bar = px.bar(
                        perf_stats.head(10),
                        x='Agent_ID',
                        y='Total_Volume',
                        color='Total_Volume',
                        text_auto='.2s',
                        title="Top 10 Agents Buying Float"
                    )
                    st.plotly_chart(fig_bar, use_container_width=True)
                
                with col_perf2:
                    st.markdown("##### Channel Mix")
                    # Show breakdown of how repayment is happening (Orange vs APS)
                    repay_df = master_df[master_df['Flow'] == 'PAYMENT']
                    if not repay_df.empty:
                        fig_pie = px.pie(repay_df, values='Amount', names='Platform', title="Repayment Methods")
                        st.plotly_chart(fig_pie, use_container_width=True)
                    else:
                        st.info("No repayment data to analyze mix.")

                st.divider()
                st.markdown("##### Full Performance Data")
                st.dataframe(perf_stats.style.format("{:,.0f}", subset=['Total_Volume', 'Avg_Tx_Size']), use_container_width=True)
            else:
                st.info("Upload Wave file to see Agent Performance.")

        # --- TAB 3: SECURITY AUDIT (The "Fraud Check" view) ---
        with tab3:
            st.header("🛡️ Security & Fraud Audit")
            
            audit_c1, audit_c2 = st.columns(2)

            with audit_c1:
                st.subheader("🚨 High-Value Alert")
                # Check across ALL platforms
                flagged_tx = master_df[master_df['Amount'] > high_val_limit]
                if not flagged_tx.empty:
                    st.error(f"Found {len(flagged_tx)} transactions > {high_val_limit:,.0f} GMD")
                    st.dataframe(
                        flagged_tx[['Timestamp', 'Platform', 'Agent_ID', 'Amount', 'Flow']], 
                        hide_index=True
                    )
                else:
                    st.success("✅ No high-value anomalies detected.")

            with audit_c2:
                st.subheader("⚠️ High Frequency (Velocity)")
                # Check for agents doing many small transfers rapidly
                if 'Timestamp' in master_df.columns:
                    # We create a simplified hour key
                    master_df['Hour'] = master_df['Timestamp'].dt.strftime('%Y-%m-%d %H:00')
                    # Count transactions per agent per hour per platform
                    velocity = master_df.groupby(['Agent_ID', 'Hour', 'Platform']).size().reset_index(name='Count')
                    high_freq = velocity[velocity['Count'] > 10] # More than 10 tx per hour
                    
                    if not high_freq.empty:
                        st.warning("Agents with unusually high transaction frequency found.")
                        st.dataframe(high_freq, hide_index=True)
                    else:
                        st.success("✅ Velocity checks passed.")

            st.subheader("💡 Cross-Platform Anomalies")
            st.markdown("""
            *Check for agents who take float on Wave but **never** pay back on official channels (Potential Cash Diversion).*
            """)
            
            # Simple check: Agents in Pivot with High Debt but 0 Repayment
            if 'Net_Balance_To_Pay' in pivot.columns:
                risky_agents = pivot[ (pivot['Total_Float_Taken'] > 10000) & (pivot['Total_Repaid'] < 1000) ]
                if not risky_agents.empty:
                    st.error(f"Found {len(risky_agents)} Risky Agents (High Float / No Repayment)")
                    st.dataframe(risky_agents[['Total_Float_Taken', 'Total_Repaid']])
                else:
                    st.success("✅ No 'Ghost' agents detected (All active agents are making repayments).")

        # --- TAB 4: RAW LOG ---
        with tab4:
            st.subheader("Unified Transaction Ledger")
            st.dataframe(master_df.sort_values('Timestamp', ascending=False), use_container_width=True)

    else:
        st.warning("Files uploaded but no valid transactions found.")
else:
    st.info("👋 Upload Wave (Float) and Orange/APS (Repayment) files to begin.")