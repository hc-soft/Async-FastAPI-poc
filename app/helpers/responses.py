"""
app.helpers.responses
---------------------

Response data access and management helper.
Handles buffering, insertion, and retrieval of user responses into tenant-specific tables.
"""

import json, uuid
from itertools import islice
from typing import Any, Dict, List, Tuple
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text as sqla_text,select
from ..models.schemas import PersonResponses

class ResponseHelper:
    """  Helper for managing responses in a per-tenant table with buffering """
    def __init__(self, db: AsyncSession, client_id: str, buffer_size:int=1000):
        """ Initialize ResponseHelper
            @param db: AsyncSession
            @param client_id: Client identifier
            @param buffer_size: Size of the in-memory buffer
        """
        self.db = db
        self.client_id = client_id  
        self.table_name = get_response_tablename(client_id)
        self.temp_table = f"{self.table_name.split('.')[1]}_temp_{str(uuid.uuid4()).replace('-','')}"
        self.buffer_size = buffer_size
        self.buffer = [None] * buffer_size
        self.row:int=0
        
        
        
    async def initialize_temp_table_async(self):
        """ Create temporary table for buffering - first command to execute"""
        sql = sqla_text(f""" CREATE TEMP TABLE {self.temp_table} AS SELECT * FROM {self.table_name} WITH NO DATA""")
        await self.db.execute(sql)
    
    def get_response(self, response )->str:
        """ Get response for insert """
        if response is None :
            return "NULL"
        else:
            return f"'{json.dumps(response)}'"

    async def save_responses_async(self):
        """ Save buffered responses to temp table """
        if self.row == 0: return
        await ensure_response_table_async(self.db, self.client_id)
        values = map(lambda i: f"('{i['id']}', {self.get_response(i['responses'])},NULL, NOW(), NOW())", self.buffer[0:self.row])
        sql = sqla_text(f"""INSERT INTO {self.temp_table} (id, responses_json, processed_questions_json, created_at, updated_at) VALUES {', '.join(values)};""")
        await self.db.execute(sql)
        r=self.row
        self.row=0
        return r
        
    async def insert_response_async(self, item: Dict[str, Any] | PersonResponses ):
        """ Insert a person's responses 
            @param item: PersonResponses dict
        """
        if isinstance(item, PersonResponses):
            item={"id": item.id, "responses":self.convert_json(item.responses) if item.responses else None}
        elif isinstance(item, dict):
            item={"id":item["id"], "responses":self.convert_json(item['responses']) if item['responses'] else None}
        else:
            raise Exception("Bad item format")
        self.buffer[self.row]= item
        self.row+=1
        if self.row >= self.buffer_size:
            await self.save_responses_async()
        
    async def finalize_async(self):
        """ Finalize by saving buffered responses and upserting to main tables 
            @return: Number of rows saved
        """
        try:
            await self.save_responses_async()
        except Exception as e:
            raise Exception(f"Error saving chunks : {e}")
        
        # Check Duplicates
        try:
            duplicates=[]
            more=False
            sql = sqla_text(f"""SELECT id, COUNT(*) AS occurrences FROM {self.temp_table} GROUP BY id HAVING COUNT(*) > 1 ORDER BY occurrences DESC;""")
            result = await self.db.execute(sql)
            for r in result.mappings():
                duplicates.append(r['id'])
                if len(duplicates)>25:
                    more=True
                    break
        except Exception as e:
            raise Exception(f"Error during duplicate checks {e}")
        if len(duplicates)>0:
            duplicate_list = ",".join(map(lambda x: f'"{x}"', duplicates))+ ",..." if more else ""
            raise Exception(f"Input contain {len(duplicates)} duplicates ({duplicate_list})")
        # Upsert from temp to main table
        try:
            sql = sqla_text(f"""
                INSERT INTO {self.table_name} (id, responses_json, processed_questions_json, created_at, updated_at)
                SELECT DISTINCT ON (id) id, responses_json, processed_questions_json, created_at, updated_at FROM {self.temp_table}
                ON CONFLICT (id) DO UPDATE SET
                    responses_json = EXCLUDED.responses_json,
                    processed_questions_json = EXCLUDED.processed_questions_json,
                    updated_at = NOW();
            """)
            await self.db.execute(sql)
        except Exception as e:
            raise Exception(f"Error updating table : {e}")
        # Drop temp table
        try:
            sql = sqla_text(f"DROP TABLE IF EXISTS {self.temp_table};")
            await self.db.execute(sql)
        except:
            pass
        await self.db.commit()
        
    async def clean_async(self):
        # Drop temp table
        try:
            sql = sqla_text(f"DROP TABLE IF EXISTS {self.temp_table};")
            await self.db.execute(sql)
        except:
            pass
        await self.db.commit()
        
    def convert_json(self,responses_json):
        """ Convert Json input to right format to store in table 
            @param responses_json : Input provided
            @return: converted json
        """
        items={}
        if isinstance(responses_json, list):
            for ans in responses_json:
                q_code = ans.get('q')
                v_code = ans.get('r')
                if q_code is not None and v_code is not None:
                    items[str(q_code)] = v_code
        elif isinstance(responses_json, dict):
            items = responses_json
        else:
            raise Exception(f"Bad format for responses")
        return items

    async def upsert_response_async(self, item: Dict[str, Any]):
        """ Insert or update a person's responses 
            @param item: Item dict
        """
        try:
            sql = sqla_text(f"""
                INSERT INTO {self.table_name} (id, responses_json, processed_questions_json, created_at, updated_at)
                VALUES (:id, :responses_json, :processed_questions_json, NOW(), NOW())
                ON CONFLICT (id) DO UPDATE SET
                    responses_json = EXCLUDED.responses_json,
                    processed_questions_json = EXCLUDED.processed_questions_json,
                    updated_at = NOW();
            """)
            items=self.convert_json(item['responses'])
            
            await self.db.execute(sql, {
                'id': item['id'],
                'responses_json': json.dumps(items),
                'processed_questions_json':None
            })
            await self.db.commit()
        except Exception as e:
            raise Exception(f"Error upserting response for id {item.get('id','unknown')}: {str(e)}")

    async def get_response_async(self, person_id: str) -> Dict[str, Any]:
        """ Get a person's responses 
            @param person_id: Person identifier
            @return: PersonResponses dict
        """
        try:
            smt = select(f"{self.table_name}").where(f"{self.table_name}.id" == person_id)
            result = await self.db.execute(smt)
            return await result.scalars.first()
        except Exception as e:
            raise Exception(f"Error fetching response for id {person_id}: {str(e)}")
        
    def split_list(lst, size):
        """ Split list into chunks
            @param lst: List to split
            @param size: Size of each chunk
            @return: List of chunks
        """
        return [lst[i:i+size] for i in range(0, len(lst), size)]
        
    async def count_async(self, filter:List[str]=None) -> int:
        """ Count number of responses 
            @param filter: Optional list of person IDs to restrict results
            @return: Number of responses
        """

        try:
            where=[]
            if filter:
                for filt in ResponseHelper.split_list(filter,200):
                    l=','.join(map (lambda x:f"'{x}'",filt))
                    where.append(f"id IN ({l})")
            if len(where)>0:
                where = " WHERE "+ " OR ".join(where)
            else:
                where=''
            
            sql = sqla_text(f"SELECT count(*) FROM {self.table_name} {where}")
            result = await self.db.execute(sql)
            return int(result.scalar_one())
            
        except Exception as e:
            raise Exception(f"Error count for client {self.client_id}: {str(e)}")

        
    async def fetch_all_responses_async(self, filter:List[str]=None, page:int=None, limit:int=1000) -> List[Dict[str, Any]]:
        """ Fetch all responses for a client 
            @param filter: Optional list of person IDs to restrict results
            @param page : Page index, None for all
            @param row_by_page: Number of row by page when page provided
            @param limit: Number of top matches to return per person (10 by default)
            @return: List of PersonResponses dictionaries
        """
        
        try:
            wherelist=[]
            if filter:
                for filt in ResponseHelper.split_list(filter,200):  # Split where clause to avoid too many items in IN
                    l=','.join(map (lambda x:f"'{x}'",filt))
                    wherelist.append(f"id in ({l})")
            where=''
            if len(wherelist)>0:
                where = " WHERE responses_json IS NOT NULL AND ("+ " OR ".join(wherelist)+")"
            else:
                where=' WHERE responses_json IS NOT NULL'
            if page is not None and page >=0:
                lmt=f" LIMIT {limit} OFFSET {page} "
            else:
                lmt=''
            sql = sqla_text(f"SELECT id, responses_json, processed_questions_json FROM {self.table_name} {where} ORDER BY id {lmt}")
            result = await self.db.execute(sql)
            rows = result.mappings().all()
            return rows
        except Exception as e:
            raise Exception(f"Error fetching responses for client {self.client_id}: {str(e)}")

    async def fetch_one_response_async(self, person_id: str) -> Dict[str, Any]:
        """ Fetch a single person's responses for a client 
            @param person_id: Person identifier
            @return: PersonResponses dictionary
        """
        table_name = get_response_tablename(self.client_id)
        sql = sqla_text(f"SELECT id, responses_json, processed_questions_json FROM {table_name} WHERE id = :person_id")
        result= await self.db.execute(sql, {'person_id': person_id})
        row = result.mappings().first()
        return row

    async def clear_async(self):
        """ Clear Response table to reload from scratch """
        table_name = get_response_tablename(self.client_id)
        sql = sqla_text(f"TRUNCATE TABLE {table_name}")
        await self.db.execute(sql)

#
# Static functions
#

def get_schema_name(client_id:str)->str:
    """ Get schema name for a client 
        @param client_id: Client identifier
        @return: Schema name
    """
    return f"client_{client_id}"

def get_response_tablename(client_id: str) -> str:
    """ Get Response table name for a client 
        @param client_id: Client identifier
        @return: Table name
    """
    return f"{get_schema_name(client_id)}.responses"

async def ensure_response_table_async(db, client_id: str):
    """ Ensure Response table exists for a client   
        @param db: AsyncSession
        @param client_id: Client identifier
    """
    try:
        schema = get_schema_name(client_id)
        table_name = get_response_tablename(client_id)
        await db.execute(sqla_text(f"CREATE SCHEMA IF NOT EXISTS {schema}"))
        create_sql = f"""
        CREATE TABLE IF NOT EXISTS {table_name} (
            id VARCHAR(100) PRIMARY KEY,
            responses_json JSONB NOT NULL,
            processed_questions_json JSONB,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
        );
        """
        await db.execute(sqla_text(create_sql))
        await db.commit()
    except Exception as e:
        raise Exception(f"Error creating table {table_name}: {str(e)}")